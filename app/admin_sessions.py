"""Isolate the platform administrator from the accounting customer's session.

The customer cookie name, path and signing key stay compatible with v3.5.
Admin requests use a different, path-scoped signed cookie. A legacy admin
must log in once after upgrading; a legacy customer cookie never authenticates
a platform admin. No passwords or credentials are stored in cookies.
"""
import copy
import hashlib
import hmac
import json

ADMIN_ROOT = '/platform-admin'
ADMIN_LOGIN = ADMIN_ROOT + '/login'
ADMIN_COOKIE = 'acis_platform_admin_v1'
CUSTOMER_COOKIE = 'session'

def admin_path(path):
    return path == ADMIN_ROOT or path.startswith(ADMIN_ROOT + '/')

def admin_secret(secret):
    return hmac.new(str(secret).encode('utf-8'), b'acis/platform-admin/session-v1', hashlib.sha256).hexdigest()

def admin_credential_tag(secret, email, password, password_hash):
    """A keyed identifier for the effective credentials, not a stored password.

    Rotating the configured admin credentials invalidates old admin sessions.
    Plain ADMIN_PASSWORD retains its previous precedence over the hash.
    """
    if not email or not (password or password_hash):return ''
    material=json.dumps([email.strip().lower(), 'password' if password else 'hash', password or password_hash],ensure_ascii=False).encode('utf-8')
    return hmac.new(admin_secret(secret).encode('ascii'), b'admin-credential-tag-v1:'+material, hashlib.sha256).hexdigest()

def activation_state(company):
    """Compare the snapshot presented in the manual activation form under lock."""
    value = f'{company.id}|{company.plan or ""}|{company.pro_until or ""}'
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

class ScopedSessionMiddleware:
    """Route each request to exactly one Starlette SessionMiddleware instance."""
    def __init__(self, app, secret_key, https_only=False, session_factory=None):
        if session_factory is None:
            from starlette.middleware.sessions import SessionMiddleware
            session_factory = SessionMiddleware
        self.customer = session_factory(app, secret_key=secret_key,
            session_cookie=CUSTOMER_COOKIE, path='/', same_site='lax', https_only=https_only)

        async def remember_admin_session(scope, receive, send):
            # Starlette has already verified/decoded the cookie at this point.
            # Snapshot the session before the application changes it.
            initial = copy.deepcopy(dict(scope.get('session', {})))
            scope['_acis_admin_initial_session'] = initial
            await app(scope, receive, send)

        self.admin = session_factory(remember_admin_session, secret_key=admin_secret(secret_key),
            session_cookie=ADMIN_COOKIE, path=ADMIN_ROOT, same_site='lax', https_only=https_only)

    async def __call__(self, scope, receive, send):
        if not admin_path(scope.get('path', '')):
            await self.customer(scope, receive, send)
            return

        async def admin_send(message):
            if message['type'] == 'http.response.start':
                # Older Starlette versions reissue cookies even for read-only GETs.
                # The polling response must not overwrite a newer login/logout/CSRF
                # cookie. Changed sessions (login, logout, flash message) still persist.
                initial = scope.get('_acis_admin_initial_session')
                unchanged = initial is not None and initial == dict(scope.get('session', {}))
                headers = []
                for key, value in message.get('headers', []):
                    low = key.lower()
                    if low in (b'cache-control', b'referrer-policy'):
                        continue
                    if unchanged and low == b'set-cookie' and value.startswith(ADMIN_COOKIE.encode('ascii') + b'='):
                        continue
                    headers.append((key, value))
                headers.extend([(b'cache-control', b'private, no-store'), (b'referrer-policy', b'strict-origin')])
                message = dict(message, headers=headers)
            await send(message)

        await self.admin(scope, receive, admin_send)
