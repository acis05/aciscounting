"""Regression for Railway HTTPS termination and strict origin allowlisting."""
import unittest
from app.admin_origin import CANONICAL_ORIGIN, normalize_origin, allowed_origins, origin_verdict
from app.admin_sessions import admin_credential_tag

class OriginPolicyTests(unittest.TestCase):
    def test_railway_proxy_mismatch_regression(self):
        # Browser is HTTPS; internal request may be HTTP and have a different host.
        headers={'origin':CANONICAL_ORIGIN,'host':'aciscounting.railway.internal',
                 'x-forwarded-host':'internal-service:8080, app.aciscounting.id',
                 'x-forwarded-proto':'http, https','sec-fetch-site':'same-origin'}
        env={'COOKIE_SECURE':'true','RAILWAY_PUBLIC_DOMAIN':'aciscounting-production.up.railway.app'}
        self.assertEqual(origin_verdict(headers,env,'http://aciscounting.railway.internal:8080'),'trusted')
        self.assertEqual(origin_verdict({'origin':'https://aciscounting-production.up.railway.app'},env),'trusted')

    def test_exact_domains_and_configured_aliases(self):
        env={'COOKIE_SECURE':'true','ADMIN_ALLOWED_ORIGINS':' https://finance.example.com,https://test.example.com:8443 '}
        for origin in (CANONICAL_ORIGIN,'https://finance.example.com','https://test.example.com:8443','https://APP.ACISCOUNTING.ID:443'):
            self.assertEqual(origin_verdict({'origin':origin},env),'trusted',origin)
        for origin in ('https://finance.example.com.evil.invalid','https://test.example.com','https://app.aciscounting.id:8443','http://app.aciscounting.id','https://evil.aciscounting.id'):
            self.assertEqual(origin_verdict({'origin':origin},env),'untrusted',origin)
        self.assertNotIn('http://finance.example.com',allowed_origins({'ADMIN_ALLOWED_ORIGINS':'http://finance.example.com'}))

    def test_malicious_domain_and_proxy_header_forgery(self):
        env={'COOKIE_SECURE':'true'}
        for origin in ('https://evil.invalid','https://app.aciscounting.id.evil.invalid','https://evil-aciscounting.id','https://app.aciscounting.id@evil.invalid','https://evil.invalid@app.aciscounting.id','https://app.aciscounting.id\\evil.invalid','https://app.aciscounting.id/fake','https://app.aciscounting.id?fake','null','','https://app.aciscounting.id:invalid','https://app.aciscounting.id, https://evil.invalid'):
            h={'origin':origin,'x-forwarded-host':'app.aciscounting.id','x-forwarded-proto':'https','host':'app.aciscounting.id'}
            self.assertEqual(origin_verdict(h,env),'untrusted',origin)
        self.assertEqual(origin_verdict({'origin':'https://evil.invalid','host':'evil.invalid','x-forwarded-host':'evil.invalid','x-forwarded-proto':'https'},env,'https://evil.invalid'),'untrusted')

    def test_referer_fallback_and_missing_requires_csrf(self):
        env={'COOKIE_SECURE':'true'}
        self.assertEqual(origin_verdict({'referer':CANONICAL_ORIGIN+'/platform-admin/login'},env),'trusted')
        self.assertEqual(origin_verdict({'referer':'https://evil.invalid/'+CANONICAL_ORIGIN},env),'untrusted')
        self.assertEqual(origin_verdict({'origin':'https://evil.invalid','referer':CANONICAL_ORIGIN},env),'untrusted')
        self.assertEqual(origin_verdict({},env),'missing')
        self.assertEqual(origin_verdict({'sec-fetch-site':'cross-site'},env),'untrusted')
        self.assertEqual(origin_verdict({'sec-fetch-site':'same-site'},env),'untrusted')
        self.assertEqual(origin_verdict({'sec-fetch-site':'same-origin'},env),'missing')

    def test_loopback_development_not_public_http(self):
        env={'COOKIE_SECURE':'false'}
        for base in ('http://localhost:8000','http://127.0.0.1:8000','http://[::1]:8000'):
            self.assertEqual(origin_verdict({'origin':base},env,base),'trusted')
        self.assertEqual(origin_verdict({'origin':'http://localhost:8001'},env,'http://localhost:8000'),'untrusted')
        self.assertEqual(origin_verdict({'origin':'http://localhost:8000'},{'COOKIE_SECURE':'true'},'http://localhost:8000'),'untrusted')
        self.assertEqual(origin_verdict({'origin':'http://random.example:8000'},env,'http://random.example:8000'),'untrusted')

    def test_credential_rotation_invalidates_old_session(self):
        before=admin_credential_tag('test-signing-secret','admin@example.test','old-secret','unused')
        self.assertEqual(before,admin_credential_tag('test-signing-secret','ADMIN@example.test','old-secret','different-unused'))
        self.assertNotEqual(before,admin_credential_tag('test-signing-secret','admin@example.test','new-secret','unused'))
        self.assertNotEqual(before,admin_credential_tag('test-signing-secret','other@example.test','old-secret','unused'))
        self.assertNotEqual(before,admin_credential_tag('different-signing-secret','admin@example.test','old-secret','unused'))
        self.assertEqual(admin_credential_tag('test','admin@example.test','',''),'')
        self.assertNotEqual(admin_credential_tag('test','admin@example.test','','hash1'),admin_credential_tag('test','admin@example.test','','hash2'))
        self.assertNotIn('old-secret',before)

if __name__=='__main__':unittest.main()
