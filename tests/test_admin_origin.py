"""Regression for Railway HTTPS termination and strict origin allowlisting."""
import ast
from pathlib import Path
import unittest
from app.admin_origin import CANONICAL_ORIGIN, normalize_origin, allowed_origins, origin_verdict, admin_request_error, origin_diagnostics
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
        for origin in ('https://evil.invalid','https://app.aciscounting.id.evil.invalid','https://evil-aciscounting.id','https://app.aciscounting.id@evil.invalid','https://evil.invalid@app.aciscounting.id','https://app.aciscounting.id\\evil.invalid','https://app.aciscounting.id/fake','https://app.aciscounting.id?fake','','https://app.aciscounting.id:invalid','https://app.aciscounting.id, https://evil.invalid'):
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

    def test_form_post_privacy_policy_regression(self):
        env={'COOKIE_SECURE':'true'}
        base='http://internal.railway:8080'
        token='test-valid-session-token'
        for headers in ({'origin':'null','sec-fetch-site':'same-origin'},
                        {'origin':'null'},
                        {'origin':'null','referer':CANONICAL_ORIGIN},
                        {'sec-fetch-site':'same-origin'}, {},
                        {'origin':CANONICAL_ORIGIN,'sec-fetch-site':'same-origin'}):
            self.assertIsNone(admin_request_error(headers,env,base,token,token),headers)
            for wrong in ('','bad',None):
                self.assertEqual(admin_request_error(headers,env,base,token,wrong),'csrf',headers)
            self.assertEqual(admin_request_error(headers,env,base,'',token),'csrf')
        for headers in ({'origin':'null','sec-fetch-site':'cross-site'},
                        {'origin':'null','sec-fetch-site':'same-site'},
                        {'origin':'null','referer':'https://foreign.example/form'},
                        {'origin':'https://foreign.example','referer':CANONICAL_ORIGIN},
                        {'origin':''}):
            self.assertEqual(admin_request_error(headers,env,base,token,token),'origin',headers)
        self.assertEqual(origin_verdict({'origin':'null'},env,base),'missing')

    def test_diagnostics_exclude_sensitive_values(self):
        msg=origin_diagnostics({'referer':'https://foreign.example/private/path?secret=xyz#token','cookie':'SECRET','sec-fetch-site':'cross-site'})
        self.assertIn('https://foreign.example',msg)
        self.assertIn('cross-site',msg)
        for sensitive in ('private','xyz','token','SECRET'):
            self.assertNotIn(sensitive,msg)
        self.assertIn('tidak valid',origin_diagnostics({'origin':'https://secret:password@foreign.example'}))

    def test_every_admin_post_uses_the_same_guard(self):
        root=Path(__file__).resolve().parents[1]
        tree=ast.parse((root/'app/main.py').read_text())
        routes=[]
        for node in tree.body:
            if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if (isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute)
                    and dec.func.attr=='post' and dec.args
                    and isinstance(dec.args[0],ast.Constant)
                    and str(dec.args[0].value).startswith('/platform-admin/')):
                    routes.append(node.name)
                    self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name)
                        and n.func.id=='admin_post_origin' for n in ast.walk(node)),node.name)
        self.assertEqual(len(routes),11)
        for template in (root/'app/templates').glob('admin_*.html'):
            self.assertNotIn('no-referrer',template.read_text(),template.name)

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
