"""Reverse-proxy-safe platform-admin origin validation.

The allowed public origins are server-side configuration, not request Host or
X-Forwarded-* headers. The canonical production domain is defined by Acis.
Explicit custom HTTPS domains and the service's Railway-generated domain
may be configured. Development loopback is permitted only with secure
cookies disabled and exact matching request origin.
"""
import hmac
import ipaddress
import re
from urllib.parse import urlsplit

CANONICAL_ORIGIN = 'https://app.aciscounting.id'
DNS_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z')

def normalize_origin(value, *, referer=False):
    if not isinstance(value,str) or not value:
        return None
    # Never interpret multi-value headers, controls, backslashes or userinfo as origins.
    if any(ord(c)<=32 or ord(c)>=127 for c in value) or ',' in value or '\\' in value:
        return None
    try:
        parsed=urlsplit(value)
        scheme=parsed.scheme.lower()
        host=parsed.hostname
        port=parsed.port
        if scheme not in ('http','https') or not host or parsed.username is not None or parsed.password is not None:
            return None
        if not referer and (parsed.path not in ('','/') or parsed.query or parsed.fragment):
            return None
        host=host.lower()
        try:
            ip=ipaddress.ip_address(host)
            host='['+ip.compressed+']' if ip.version==6 else ip.compressed
        except ValueError:
            if len(host)>253 or not all(DNS_LABEL.fullmatch(label) for label in host.split('.')):
                return None
        if port is not None and not 1<=port<=65535:return None
        suffix='' if port is None or (scheme,port) in (('https',443),('http',80)) else f':{port}'
        return f'{scheme}://{host}{suffix}'
    except (ValueError,TypeError,UnicodeError):
        return None

def allowed_origins(environ, request_base_origin=None):
    allowed={CANONICAL_ORIGIN}
    railway=environ.get('RAILWAY_PUBLIC_DOMAIN','').strip()
    if railway:
        normalized=normalize_origin('https://'+railway)
        if normalized:allowed.add(normalized)
    for value in environ.get('ADMIN_ALLOWED_ORIGINS','').split(','):
        normalized=normalize_origin(value.strip())
        # Explicit production aliases must be HTTPS.
        if normalized and normalized.startswith('https://'):allowed.add(normalized)
    # Local-only HTTP development support, never derive production origins
    # from forwarded headers or arbitrary client-controlled hostnames.
    if environ.get('COOKIE_SECURE','false').strip().lower()!='true':
        local=normalize_origin(request_base_origin)
        if local:
            host=urlsplit(local).hostname
            if host in ('localhost','127.0.0.1','::1'):
                allowed.add(local)
    return allowed

def origin_verdict(headers, environ, request_base_origin=None):
    """Classify the browser source; every POST separately requires CSRF.

    HTML form POSTs can legitimately send Origin: null due to a referrer
    policy or browser privacy controls. Treat that opaque origin like an
    absent origin, never like an allowlisted one. A foreign explicit origin
    (or contradictory Referer/fetch metadata on an opaque request) is denied.
    """
    allowed=allowed_origins(environ,request_base_origin)
    origin=headers.get('origin')
    if origin is not None and origin != 'null':
        return 'trusted' if normalize_origin(origin) in allowed else 'untrusted'
    if headers.get('sec-fetch-site','').lower() in ('cross-site','same-site'):
        return 'untrusted'
    referer=headers.get('referer')
    if referer is not None:
        if normalize_origin(referer,referer=True) not in allowed:
            return 'untrusted'
        if origin is None:
            return 'trusted'
    return 'missing'

def admin_request_error(headers, environ, request_base_origin, expected_csrf, provided_csrf):
    """Return an error category, or None only for an origin + token that pass.

    Origin validation never replaces the signed-session CSRF token, including
    on login. Even an allowlisted Origin cannot authorize a tokenless POST.
    """
    if origin_verdict(headers,environ,request_base_origin)=='untrusted':
        return 'origin'
    if not isinstance(expected_csrf,str) or not expected_csrf or not isinstance(provided_csrf,str):
        return 'csrf'
    if not hmac.compare_digest(expected_csrf.encode('utf-8'),provided_csrf.encode('utf-8')):
        return 'csrf'
    return None

def origin_diagnostics(headers):
    """Safe diagnostics: no URL paths, query strings, raw headers or cookies."""
    origin=headers.get('origin')
    if origin is None:
        referer=headers.get('referer')
        source='tidak dikirim' if referer is None else 'Referer '+(normalize_origin(referer,referer=True) or 'tidak valid')
    elif origin=='null':
        source='null'
    else:
        source=normalize_origin(origin) or 'tidak valid'
    fetch_site=headers.get('sec-fetch-site','').lower()
    if fetch_site not in ('same-origin','same-site','cross-site','none'):
        fetch_site='tidak dikirim / tidak dikenal'
    return f'Asal: {source}; tipe permintaan: {fetch_site}.'
