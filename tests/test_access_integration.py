"""HTTP permission regression tests using the isolated SQLite fixture.
Requires requirements.txt plus httpx==0.28.1. Never uses production DB.
"""
import unittest
import uuid
from datetime import timedelta
import test_transactions as fixture
from test_transactions import TestClient, app, Session, Company, Document
from app.main import RoleRule, User, Master
from app.permissions import APP_VERSION, business_today

# Reuse the isolated setup without inheriting its individual regression methods.
class AccessIntegrationTests(unittest.TestCase):
    setUp=fixture.TransactionsTests.setUp
    save=fixture.TransactionsTests.save
    assert_recorded=fixture.TransactionsTests.assert_recorded

    def add_sales(self):
        email=str(uuid.uuid4())+'@example.com'
        r=self.client.post('/access/add',data={'name':'Sales','email':email,'password':'MemberPassword2026','role':'sales'},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        member=TestClient(app);member.__enter__();self.addCleanup(member.__exit__,None,None,None)
        r=member.post('/login',data={'email':email,'password':'MemberPassword2026'},follow_redirects=False)
        self.assertEqual(r.status_code,303)
        return member,email

    def save_rules(self,**flags):
        payload={'role':'sales','rules_version':APP_VERSION,**flags}
        r=self.client.post('/access/rules',data=payload,follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)

    def test_granular_rules_http(self):
        visible=self.save('journal','JU-VISIBLE',{'account[]':['6000','1000'],'debit[]':['5000','0'],'credit[]':['0','5000'],'line_party_id[]':['0','0']})
        self.save('cash_in','KM-HIDDEN',{'cash_bank_account':'1000','counter_account[]':'4000','counter_amount[]':'10000'})
        member,email=self.add_sales()
        self.save_rules(**{'documents/journal_view':'1','documents/journal_create':'1',
                         'transactions_view':'1','masters/customer_view':'1','masters/customer_create':'1',
                         'reports/profit_view':'1','access_view':'1'})
        self.assertEqual(member.get('/').url.path,'/settings/plan')
        self.assertEqual(member.get('/settings/plan').status_code,200)
        self.assertIn('PRO Aktif',member.get('/settings/plan').text)
        self.assertEqual(member.get('/documents/journal').status_code,200)
        self.assertEqual(member.get('/documents/cash_in').status_code,403)
        self.assertEqual(member.get('/masters/supplier').status_code,403)
        overview=member.get('/transactions').text
        self.assertIn('JU-VISIBLE',overview); self.assertNotIn('KM-HIDDEN',overview)
        fields={'number':'JU-MEMBER','date':'19/12/2026','account[]':['6000','1000'],'debit[]':['500','0'],'credit[]':['0','500'],'line_party_id[]':['0','0']}
        self.assertEqual(member.post('/documents/journal',data=fields,follow_redirects=False).status_code,303)
        for action in ('edit','delete'):
            self.assertEqual(member.post(f'/documents/journal/{visible}/{action}',data=fields,follow_redirects=False).status_code,403)
        for action in ('post','reopen'):
            self.assertEqual(member.post(f'/documents/journal/{visible}/{action}',data=fields,follow_redirects=False).status_code,410)
        with Session() as s:
            d=s.query(Document).filter_by(company_id=self.cid,number='JU-MEMBER').one()
            self.assertEqual(d.status,'posted')
        self.assertEqual(member.post('/documents/cash_in',data={'number':'NO','date':'19/12/2026'},follow_redirects=False).status_code,403)
        self.assertEqual(member.get('/documents/sale/template.xlsx').status_code,403)
        self.assertEqual(member.get('/reports/profit').status_code,200)
        self.assertEqual(member.get('/reports/balance').status_code,403)
        self.assertEqual(member.get('/subledger').status_code,403)
        self.assertEqual(member.get('/print-design').status_code,403)
        self.assertEqual(member.post('/print-design',data={},follow_redirects=False).status_code,403)
        self.assertEqual(member.post('/settings',data={'theme':'dark'},follow_redirects=False).status_code,403)
        self.assertEqual(member.post('/masters/customer',data={'code':'C-MEMBER','name':'New'},follow_redirects=False).status_code,303)
        with Session() as s:
            mid=s.query(Master).filter_by(company_id=self.cid,kind='customer',code='C-MEMBER').one().id
        self.assertEqual(member.post(f'/masters/customer/{mid}/edit',data={'code':'C-MEMBER','name':'Changed'},follow_redirects=False).status_code,403)
        self.assertEqual(member.post(f'/masters/customer/{mid}/delete',follow_redirects=False).status_code,403)
        html=member.get('/access').text
        self.assertNotIn('Tambah Pengguna</h2>',html)
        self.assertEqual(member.post('/access/rules',data={'role':'sales','rules_version':APP_VERSION},follow_redirects=False).status_code,403)
        self.assertEqual(member.post('/access/add',data={'name':'No','email':'no@example.com','password':'TestPassword2026','role':'viewer'},follow_redirects=False).status_code,403)

    def test_direct_edit_delete_use_crud_only(self):
        did=self.save('journal','JU-RECORDED',{'account[]':['6000','1000'],'debit[]':['50','0'],'credit[]':['0','50'],'line_party_id[]':['0','0']})
        member,_=self.add_sales()
        self.save_rules(**{'documents/journal_view':'1','documents/journal_edit':'1','documents/journal_delete':'1'})
        self.assertEqual(member.post(f'/documents/journal/{did}/reopen',follow_redirects=False).status_code,410)
        fields={'number':'JU-RECORDED','date':'19/12/2026','account[]':['6000','1000'],'debit[]':['70','0'],'credit[]':['0','70'],'line_party_id[]':['0','0']}
        r=member.post(f'/documents/journal/{did}/edit',data=fields,follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        self.assert_recorded('journal',did)
        r=member.post(f'/documents/journal/{did}/delete',follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        with Session() as s:self.assertIsNone(s.get(Document,did))

    def test_plan_expired_falls_back_to_free(self):
        with Session.begin() as s:
            c=s.get(Company,self.cid);c.plan='pro';c.pro_until=(business_today()-timedelta(days=1)).isoformat()
        html=self.client.get('/settings/plan').text
        self.assertIn('FREE · PRO berakhir',html)
        self.assertIn('Rp388.000',html)
        self.assertIn('Rp 388.000',self.client.get('/settings/upgrade').text)
        self.assertEqual(self.client.get('/documents/sale/template.xlsx').status_code,403)

if __name__=='__main__':
    unittest.main()
