"""Real isolated SQLite + real signed cookies; requires server deps + httpx."""
import os,re,unittest,uuid
from unittest.mock import patch
import test_transactions as fixture
from test_transactions import TestClient, app, Session, Company
from app.admin_sessions import ADMIN_COOKIE, activation_state
from app.permissions import business_today
from app.billing import subscription_period

class AdminActivationIntegrationTests(unittest.TestCase):
    setUp=fixture.TransactionsTests.setUp

    def configure_admin(self):
        ctx=patch.dict(os.environ,{'ADMIN_EMAIL':'admin@example.com','ADMIN_PASSWORD':'TestAdminSecret!2026','ADMIN_PASSWORD_HASH':''})
        ctx.start();self.addCleanup(ctx.stop)

    def login_admin(self,client,origin='https://app.aciscounting.id'):
        login=client.get('/platform-admin/login?expired=1')
        self.assertEqual(login.headers['referrer-policy'],'strict-origin')
        token=re.search(r'name="csrf" value="([^"]+)"',login.text).group(1)
        response=client.post('/platform-admin/login',headers={'Origin':origin,'Sec-Fetch-Site':'same-origin','X-Forwarded-Proto':'http','X-Forwarded-Host':'internal.railway'},data={'email':'admin@example.com','password':'TestAdminSecret!2026','csrf':token},follow_redirects=False)
        self.assertEqual(response.status_code,303,response.text)
        self.assertEqual(response.headers['location'],'/platform-admin')
        self.assertIn(ADMIN_COOKIE+'=',response.headers['set-cookie'])
        self.assertNotIn('session=',response.headers['set-cookie'])
        return response

    def test_same_browser_can_activate_both_packages_and_keep_customer_session(self):
        self.configure_admin()
        with Session.begin() as s:
            c=s.get(Company,self.cid);c.plan='free';c.pro_until=''
        self.assertEqual(self.client.get('/settings/plan').status_code,200)
        self.login_admin(self.client,origin='null') # opaque-origin regression; same cookie jar
        self.assertEqual(self.client.get('/settings/plan').status_code,200)
        self.assertEqual(self.client.get('/platform-admin').status_code,200)
        self.assertNotIn('set-cookie',self.client.get('/platform-admin/billing/count').headers)
        html=self.client.get('/platform-admin').text
        token=re.search(r'name="csrf" value="([^"]+)"',html).group(1)
        for cycle in ('monthly','annual'):
            with Session() as s:
                c=s.get(Company,self.cid);snapshot=activation_state(c)
                expected=subscription_period(c.plan,c.pro_until,business_today(),cycle)[1].isoformat()
            payload={'csrf':token,'expected_state':snapshot,'billing_cycle':cycle}
            r=self.client.post(f'/platform-admin/company/{self.cid}/pro',data=payload,headers={'Origin':'null','Sec-Fetch-Site':'same-origin','X-Forwarded-Proto':'http','X-Forwarded-Host':'internal.railway'},follow_redirects=True)
            self.assertEqual(r.status_code,200,r.text)
            self.assertIn('Berhasil mengaktifkan PRO',r.text)
            with Session() as s:self.assertEqual(s.get(Company,self.cid).pro_until,expected)
            # Reusing the same browser form must not extend the duration again.
            r=self.client.post(f'/platform-admin/company/{self.cid}/pro',data=payload,headers={'Origin':'null','Sec-Fetch-Site':'same-origin','X-Forwarded-Proto':'http','X-Forwarded-Host':'internal.railway'},follow_redirects=True)
            self.assertIn('Paket perusahaan sudah berubah',r.text)
            with Session() as s:self.assertEqual(s.get(Company,self.cid).pro_until,expected)
            self.assertIn('PRO Aktif',self.client.get('/settings/plan').text)
        # Customer logout doesn't discard the separate admin cookie.
        self.client.post('/logout',follow_redirects=False)
        self.assertEqual(self.client.get('/platform-admin').status_code,200)
        # New customer login/registration while admin is open is isolated as well.
        email=str(uuid.uuid4())+'@example.com'
        self.client.post('/register',data={'name':'New','email':email,'password':'TestPassword2026','company':'New','whatsapp':'081234567890'},follow_redirects=False)
        self.assertEqual(self.client.get('/platform-admin').status_code,200)
        self.client.post('/platform-admin/logout',data={'csrf':token},follow_redirects=False)
        self.assertEqual(self.client.get('/settings/plan').status_code,200)
        expired=self.client.get('/platform-admin',follow_redirects=False)
        self.assertEqual(expired.status_code,303);self.assertIn('/platform-admin/login',expired.headers['location'])

    def test_origin_rejected_before_login_and_token_fallback(self):
        self.configure_admin()
        credentials={'email':'admin@example.com','password':'TestAdminSecret!2026'}
        path='/platform-admin/login'
        for origin in ('https://evil.example','https://app.aciscounting.id.evil.example'):
            r=self.client.post(path,headers={'Origin':origin,'X-Forwarded-Host':'app.aciscounting.id','X-Forwarded-Proto':'https'},data=credentials,follow_redirects=False)
            self.assertEqual(r.status_code,403,r.text)
            self.assertIn('Origin permintaan tidak valid',r.text)
        self.assertEqual(self.client.post(path,data=credentials,follow_redirects=False).status_code,403)
        login=self.client.get(path)
        token=re.search(r'name="csrf" value="([^"]+)"',login.text).group(1)
        for headers in ({'Origin':'https://app.aciscounting.id'},{'Origin':'null'}):
            denied=self.client.post(path,headers=headers,data=credentials,follow_redirects=False)
            self.assertEqual(denied.status_code,403)
            self.assertIn('Form tidak valid',denied.text)
        self.assertEqual(self.client.post(path,headers={'Origin':'null','Sec-Fetch-Site':'cross-site'},data={**credentials,'csrf':token},follow_redirects=False).status_code,403)
        self.assertEqual(self.client.post(path,headers={'Origin':'null','Sec-Fetch-Site':'same-origin'},data={**credentials,'csrf':token},follow_redirects=False).status_code,303)
        self.assertEqual(self.client.get('/platform-admin').status_code,200)
        # Password changed in deployment config: the old admin cookie is no longer valid.
        with patch.dict(os.environ,{'ADMIN_PASSWORD':'NewAdminSecret!2026'}):
            denied=self.client.get('/platform-admin',follow_redirects=False)
            self.assertEqual(denied.status_code,303)
            self.assertIn('/platform-admin/login',denied.headers['location'])

    def test_missing_admin_and_invalid_csrf_never_activate(self):
        self.configure_admin()
        with Session.begin() as s:
            c=s.get(Company,self.cid);c.plan='free';c.pro_until=''
        payload={'csrf':'invalid','billing_cycle':'annual'}
        path=f'/platform-admin/company/{self.cid}/pro'
        r=self.client.post(path,data=payload,follow_redirects=False)
        self.assertEqual(r.status_code,403);self.assertIn('Login Admin',r.text)
        self.login_admin(self.client)
        r=self.client.post(path,data=payload,follow_redirects=False)
        self.assertEqual(r.status_code,403)
        with Session() as s:self.assertEqual(s.get(Company,self.cid).plan,'free')
        token=re.search(r'name="csrf" value="([^"]+)"',self.client.get('/platform-admin/login?expired=1').text).group(1)
        bad=self.client.post('/platform-admin/login',headers={'Origin':'https://app.aciscounting.id','X-Forwarded-Proto':'http','X-Forwarded-Host':'internal.railway'},data={'email':'admin@example.com','password':'wrong','csrf':token},follow_redirects=False)
        self.assertEqual(bad.status_code,401)
        self.assertIn('Email atau password administrator',bad.text)
        regular=self.client.post('/login',data={'email':'admin@example.com','password':'wrong'},follow_redirects=False)
        self.assertEqual(regular.status_code,401);self.assertIn('/platform-admin/login',regular.text)

if __name__=='__main__':unittest.main()
