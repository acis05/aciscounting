"""HTTP checks for new modules using the isolated SQLite regression fixture.
Requires server dependencies plus httpx==0.28.1.
"""
import uuid,unittest
import test_transactions as fixture
from test_transactions import TestClient,app,Session,Company,Master,Document,Journal,Stock
from app.permissions import APP_VERSION

class AnalyticsIntegrationTests(unittest.TestCase):
    setUp=fixture.TransactionsTests.setUp
    save=fixture.TransactionsTests.save
    assert_recorded=fixture.TransactionsTests.assert_recorded
    lines=fixture.TransactionsTests.lines

    def test_reports_quote_and_read_only(self):
        did=self.save('purchase','PRICE-PB1',self.lines('purchase'))
        fields=self.lines('purchase')
        fields['price[]']=['120000','120000']
        self.save('purchase','PRICE-PB2',fields)
        self.save('sale','PRICE-PJ1',self.lines('sale'))
        with Session() as s:
            before=tuple(s.query(c).filter_by(company_id=self.cid).count() for c in (Document,Journal,Stock))
        dates={'start':'2026-12-01','end':'2026-12-31'}
        for name,expected in [('smart_audit','Smart Audit'),('cash_explanation','Rekonsiliasi sesuai')]:
            r=self.client.get('/reports/'+name,params=dates)
            self.assertEqual(r.status_code,200,r.text);self.assertIn(expected,r.text)
        r=self.client.get('/reports/price_intelligence',params={**dates,'item_id':self.item})
        self.assertEqual(r.status_code,200,r.text)
        for text in ('PRICE-PB1','PRICE-PB2','120.000,00','100.000,00'):self.assertIn(text,r.text)
        r=self.client.get('/analytics/price_quote',params={'item_id':self.item,'end':'2026-12-31','exclude_id':did})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['count'],1)
        self.assertEqual(r.json()['latest_gross'],'120000.00')
        self.assertEqual(r.headers.get('cache-control'),'no-store')
        self.assertEqual(self.client.get('/reports/smart_audit',params={'start':'2026-12-31','end':'2026-12-01'}).status_code,400)
        with Session() as s:
            after=tuple(s.query(c).filter_by(company_id=self.cid).count() for c in (Document,Journal,Stock))
        self.assertEqual(before,after)

    def test_permission_and_tenant_boundary(self):
        with Session.begin() as s:
            c=Company(name='Other tenant');s.add(c);s.flush()
            i=Master(company_id=c.id,kind='item',code='SECRET',name='Secret item');s.add(i);s.flush();other=i.id
        self.assertEqual(self.client.get('/reports/price_intelligence',params={'item_id':other}).status_code,404)
        self.assertEqual(self.client.get('/analytics/price_quote',params={'item_id':other}).status_code,404)
        email=str(uuid.uuid4())+'@example.com'
        r=self.client.post('/access/add',data={'name':'Sales','email':email,'password':'MemberPassword2026','role':'sales'},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        with TestClient(app) as member:
            member.post('/login',data={'email':email,'password':'MemberPassword2026'},follow_redirects=False)
            self.assertEqual(member.get('/reports/smart_audit').status_code,403)
            self.assertEqual(member.get('/reports/cash_explanation').status_code,403)
            self.assertEqual(member.get('/reports/price_intelligence').status_code,403)
            self.assertEqual(member.get('/analytics/price_quote',params={'item_id':self.item}).status_code,403)
            r=self.client.post('/access/rules',data={'role':'sales','rules_version':APP_VERSION,'reports/price_intelligence_view':'1'},follow_redirects=False)
            self.assertEqual(r.status_code,303,r.text)
            self.assertEqual(member.get('/reports/price_intelligence').status_code,200)
            # Inline quote also requires purchase-module view even after granting analysis.
            self.assertEqual(member.get('/analytics/price_quote',params={'item_id':self.item}).status_code,403)
            r=self.client.post('/access/rules',data={'role':'sales','rules_version':APP_VERSION,'reports/price_intelligence_view':'1','documents/purchase_view':'1'},follow_redirects=False)
            self.assertEqual(r.status_code,303,r.text)
            self.assertEqual(member.get('/analytics/price_quote',params={'item_id':self.item}).status_code,200)

if __name__=='__main__':unittest.main()
