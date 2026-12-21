"""Unit tests of route isolation/response filtering; no DB or Starlette deps."""
import asyncio
import json
import unittest
from types import SimpleNamespace
from app.admin_sessions import (ScopedSessionMiddleware, admin_path, admin_secret,
                                activation_state, ADMIN_COOKIE, CUSTOMER_COOKIE)

class MockSessionMiddleware:
    """Stub the Starlette interface, including its older always-write behavior.

    This tests the application's scope selection and response filtering,
    not cryptographic signing or the HTTP cookie jar.
    """
    def __init__(self, app, **kwargs):
        self.app=app
        self.config=kwargs
    async def __call__(self, scope, receive, send):
        scope['session']=dict(scope.get('mock_cookies',{}).get(self.config['session_cookie'],{}))
        async def wrapper(message):
            if message['type']=='http.response.start':
                cookie=self.config['session_cookie'].encode()+b'='+json.dumps(scope['session']).encode()
                message=dict(message, headers=message.get('headers',[])+[(b'set-cookie',cookie)])
            await send(message)
        await self.app(scope,receive,wrapper)

class AdminSessionTests(unittest.IsolatedAsyncioTestCase):
    def test_exact_admin_path_and_key(self):
        for path in ('/platform-admin','/platform-admin/login','/platform-admin/company/1/pro'):
            self.assertTrue(admin_path(path))
        for path in ('/','/login','/settings/upgrade','/platform-admin-other','/static/billing-admin.js'):
            self.assertFalse(admin_path(path))
        self.assertEqual(admin_secret('secret'),admin_secret('secret'))
        self.assertNotEqual(admin_secret('secret'),'secret')
        self.assertNotEqual(admin_secret('secret'),admin_secret('secret2'))

    async def dispatch(self,path,cookies=None,update=None):
        async def app(scope,receive,send):
            if update is not None:
                scope['session'].clear();scope['session'].update(update)
            await send({'type':'http.response.start','status':200,'headers':[]})
            await send({'type':'http.response.body','body':b''})
        m=ScopedSessionMiddleware(app,'secret',True,session_factory=MockSessionMiddleware)
        scope={'type':'http','path':path,'mock_cookies':cookies or {}}
        sent=[]
        async def recv():return {}
        async def send(message):sent.append(message)
        await m(scope,recv,send)
        return m,scope,sent[0]['headers']

    async def test_admin_and_customer_login_isolated(self):
        cookies={CUSTOMER_COOKIE:{'uid':12}, ADMIN_COOKIE:{'platform_admin':True}}
        m,scope,headers=await self.dispatch('/platform-admin',cookies)
        self.assertEqual(scope['session'],{'platform_admin':True})
        self.assertEqual(m.customer.config['path'],'/')
        self.assertEqual(m.admin.config['path'],'/platform-admin')
        self.assertEqual(m.admin.config['session_cookie'],ADMIN_COOKIE)
        self.assertTrue(m.admin.config['https_only'])
        self.assertNotEqual(m.customer.config['secret_key'],m.admin.config['secret_key'])
        self.assertIn((b'cache-control',b'private, no-store'),headers)
        self.assertIn((b'referrer-policy',b'strict-origin'),headers)
        self.assertFalse(any(k==b'set-cookie' for k,v in headers))
        _,scope,headers=await self.dispatch('/login',cookies,{'uid':13})
        self.assertEqual(scope['session'],{'uid':13})
        self.assertTrue(any(k==b'set-cookie' and v.startswith(b'session=') for k,v in headers))
        _,scope,headers=await self.dispatch('/platform-admin/login',cookies,{'platform_admin':True,'billing_csrf':'new'})
        self.assertEqual(scope['session']['billing_csrf'],'new')
        self.assertTrue(any(k==b'set-cookie' and v.startswith(ADMIN_COOKIE.encode()+b'=') for k,v in headers))
        _,scope,headers=await self.dispatch('/platform-admin/logout',cookies,{})
        self.assertEqual(scope['session'],{})
        self.assertTrue(any(k==b'set-cookie' and v.startswith(ADMIN_COOKIE.encode()+b'=') for k,v in headers))

    async def test_legacy_admin_cookie_cannot_authenticate_admin(self):
        _,scope,_=await self.dispatch('/platform-admin', {CUSTOMER_COOKIE:{'platform_admin':True}})
        self.assertEqual(scope['session'],{})
        _,scope,_=await self.dispatch('/login', {ADMIN_COOKIE:{'platform_admin':True}})
        self.assertEqual(scope['session'],{})

    async def test_polling_does_not_reissue_read_only_cookie(self):
        saved={ADMIN_COOKIE:{'platform_admin':True,'billing_csrf':'original'}}
        _,scope,headers=await self.dispatch('/platform-admin/billing/count',saved)
        self.assertEqual(scope['session']['billing_csrf'],'original')
        self.assertFalse(any(k==b'set-cookie' for k,v in headers))

    def test_activation_snapshot(self):
        c=SimpleNamespace(id=1,plan='free',pro_until='')
        initial=activation_state(c)
        self.assertEqual(initial,activation_state(c))
        c.plan='pro';c.pro_until='2027-01-20'
        self.assertNotEqual(initial,activation_state(c))
        c.id=2
        self.assertNotEqual(activation_state(c),activation_state(SimpleNamespace(id=1,plan='pro',pro_until='2027-01-20')))

if __name__=='__main__':unittest.main()
