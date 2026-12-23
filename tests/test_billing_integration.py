"""End-to-end isolated SQLite checks. Install server requirements + httpx."""
import os,re,unittest,uuid
from unittest.mock import patch
import test_transactions as fixture
from test_transactions import TestClient,app,Session,Company
from app.main import BillingInvoice,BillingProof,BillingEmail
from app.permissions import business_today
from app.billing import annual_period,subscription_period

class BillingIntegrationTests(unittest.TestCase):
    setUp=fixture.TransactionsTests.setUp
    def csrf(self,client,path):
        r=client.get(path);self.assertEqual(r.status_code,200,r.text)
        self.assertRegex(r.text,r'name="csrf" value="[^"]+"')
        return re.search(r'name="csrf" value="([^"]+)"',r.text).group(1)
    def invoice(self,client=None,cycle='annual'):
        client=client or self.client
        token=self.csrf(client,'/settings/upgrade')
        fields=dict(csrf=token,company_name='PT Test Billing',pic_name='PIC Test',whatsapp='081234567890',billing_cycle=cycle)
        r=client.post('/settings/upgrade/create',data=fields,follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        return int(r.headers['location'].split('invoice=')[1]),fields
    def upload(self,bid,token,content=b'%PDF-1.4\n%%EOF'):
        return self.client.post(f'/settings/upgrade/{bid}/upload',data={'csrf':token,'sender_name':'PIC Test','payment_date':business_today().isoformat(),'note':''},files={'receipt':('proof.pdf',content,'application/pdf')},follow_redirects=False)
    def get_admin(self):
        ctx=patch.dict(os.environ,{'ADMIN_EMAIL':'admin@example.com','ADMIN_PASSWORD':'AdminPassword!2026','BILLING_SMTP_HOST':'','BILLING_FROM_EMAIL':'','BILLING_RESEND_API_KEY':''})
        ctx.start();self.addCleanup(ctx.stop)
        client=TestClient(app);client.__enter__();self.addCleanup(client.__exit__,None,None,None)
        token=re.search(r'name="csrf" value="([^"]+)"',client.get('/platform-admin/login').text).group(1)
        r=client.post('/platform-admin/login',headers={'Origin':'https://app.aciscounting.id','X-Forwarded-Proto':'http','X-Forwarded-Host':'internal.railway'},data={'email':'admin@example.com','password':'AdminPassword!2026','csrf':token},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text);return client
    def review_fields(self,admin,bid):
        token=self.csrf(admin,'/platform-admin/billing/'+str(bid))
        with Session() as s:
            p=s.query(BillingProof).filter_by(invoice_id=bid).order_by(BillingProof.id.desc()).first();pid=p.id
        return {'csrf':token,'proof_id':str(pid),'decision':'approve','confirmed':'yes','bank_reference':'BANK-'+uuid.uuid4().hex}
    def test_invoice_upload_approval_idempotent(self):
        admin=self.get_admin()
        with Session.begin() as s:
            c=s.get(Company,self.cid);c.plan='free';c.pro_until=''
        bid,fields=self.invoice()
        duplicate=self.client.post('/settings/upgrade/create',data=fields,follow_redirects=False)
        self.assertEqual(duplicate.status_code,303);self.assertIn('invoice='+str(bid),duplicate.headers['location'])
        html=self.client.get('/settings/upgrade?invoice='+str(bid)).text
        for field in ('PT Test Billing','PIC Test','+6281234567890','7015-888-938','Rp 388.000','1×24 jam'):self.assertIn(field,html)
        pdf=self.client.get(f'/settings/upgrade/{bid}/invoice.pdf');self.assertEqual(pdf.status_code,200);self.assertTrue(pdf.content.startswith(b'%PDF'))
        self.assertEqual(self.upload(bid,fields['csrf'],b'<svg>invalid</svg>').status_code,400)
        self.assertEqual(self.upload(bid,fields['csrf']).status_code,303)
        self.assertEqual(self.upload(bid,fields['csrf']).status_code,303)
        with Session() as s:
            self.assertEqual(s.get(Company,self.cid).plan,'free')
            self.assertEqual(s.query(BillingProof).filter_by(invoice_id=bid).count(),1)
            self.assertEqual(s.get(BillingInvoice,bid).status,'review')
        self.assertEqual(admin.get('/platform-admin/billing/count').status_code,200)
        self.assertIn('PT Test Billing',admin.get('/platform-admin/billing').text)
        payload=self.review_fields(admin,bid)
        self.assertEqual(admin.post(f'/platform-admin/billing/{bid}/review',data={**payload,'csrf':'bad'},follow_redirects=False).status_code,403)
        self.assertEqual(admin.post(f'/platform-admin/billing/{bid}/review',data={**payload,'confirmed':''},follow_redirects=False).status_code,400)
        self.assertEqual(admin.post(f'/platform-admin/billing/{bid}/review',data=payload,follow_redirects=False).status_code,303)
        expected=annual_period('free','',business_today())[1].isoformat()
        self.assertEqual(admin.post(f'/platform-admin/billing/{bid}/review',data=payload,follow_redirects=False).status_code,303)
        with Session() as s:
            c=s.get(Company,self.cid);o=s.get(BillingInvoice,bid)
            self.assertEqual(o.status,'approved');self.assertEqual(c.pro_until,expected);self.assertEqual(c.plan,'pro')
            self.assertEqual(s.query(BillingEmail).filter_by(invoice_id=bid,status='disabled').count(),3)
        # Same file across a second invoice should not be approved.
        new,fields2=self.invoice()
        self.assertEqual(self.upload(new,fields2['csrf']).status_code,303)
        self.assertEqual(admin.post(f'/platform-admin/billing/{new}/review',data=self.review_fields(admin,new),follow_redirects=False).status_code,409)
        with Session() as s:self.assertEqual(s.get(Company,self.cid).pro_until,expected)
    def test_monthly_and_notification(self):
        admin=self.get_admin()
        with Session.begin() as s:
            c=s.get(Company,self.cid);c.plan='free';c.pro_until=''
        bid,fields=self.invoice(cycle='monthly')
        self.assertIn('PRO Bulanan', self.client.get('/settings/upgrade?invoice='+str(bid)).text)
        with Session() as s:
            order=s.get(BillingInvoice,bid)
            self.assertEqual((order.amount,order.billing_cycle),(49000,'monthly'))
        with patch.dict(os.environ,{'BILLING_RESEND_API_KEY':'re_test','BILLING_FROM_EMAIL':'billing@example.com'}),patch('app.billing.send_email',return_value='sent') as send:
            self.assertEqual(self.upload(bid,fields['csrf'],b'%PDF-1.4\n% monthly fixture\n%%EOF').status_code,303)
            self.assertEqual(self.upload(bid,fields['csrf'],b'%PDF-1.4\n% monthly fixture\n%%EOF').status_code,303)
            send.assert_called_once()
            self.assertEqual(send.call_args.args[0],'info@acisindonesia.com')
            self.assertIn('PRO Bulanan',send.call_args.args[2])
            self.assertIsNone(send.call_args.args[3])
            token=self.csrf(admin,'/platform-admin/billing')
            self.assertEqual(admin.post('/platform-admin/billing/test-email',data={'csrf':token},follow_redirects=False).status_code,303)
            self.assertEqual(send.call_count,2)
        self.assertIn('PRO Bulanan',admin.get('/platform-admin/billing?cycle=monthly').text)
        payload=self.review_fields(admin,bid);payload['billing_cycle']='annual'
        expected=subscription_period('free','',business_today(),'monthly')[1].isoformat()
        self.assertEqual(admin.post(f'/platform-admin/billing/{bid}/review',data=payload,follow_redirects=False).status_code,303)
        self.assertEqual(admin.post(f'/platform-admin/billing/{bid}/review',data=payload,follow_redirects=False).status_code,303)
        with Session() as s:self.assertEqual(s.get(Company,self.cid).pro_until,expected)
        token=self.csrf(admin,'/platform-admin/billing')
        self.assertEqual(admin.post(f'/platform-admin/company/{self.cid}/pro',data={'csrf':token,'billing_cycle':'monthly'},follow_redirects=False).status_code,303)
        with Session() as s:self.assertEqual(s.get(Company,self.cid).pro_until,subscription_period('pro',expected,business_today(),'monthly')[1].isoformat())
    def test_tenant_and_review_revision(self):
        admin=self.get_admin();bid,fields=self.invoice();self.assertEqual(self.upload(bid,fields['csrf']).status_code,303)
        payload=self.review_fields(admin,bid)
        r=admin.post(f'/platform-admin/billing/{bid}/review',data={**payload,'decision':'revision','review_note':'Mohon bukti yang jelas.'},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text);self.assertIn('Mohon bukti yang jelas.',self.client.get('/settings/upgrade?invoice='+str(bid)).text)
        other=TestClient(app)
        with other:
            r=other.post('/register',data={'name':'Other','email':str(uuid.uuid4())+'@example.com','password':'TestPassword2026','company':'Other','whatsapp':'081234567891'},follow_redirects=False)
            self.assertEqual(r.status_code,303)
            self.assertEqual(other.get('/settings/upgrade?invoice='+str(bid)).status_code,404)
            self.assertEqual(other.get(f'/settings/upgrade/{bid}/invoice.pdf').status_code,404)
            denied=other.get('/platform-admin/billing',follow_redirects=False)
            self.assertEqual(denied.status_code,303)
            self.assertEqual(denied.headers['location'],'/platform-admin/login?expired=1')
            self.assertEqual(other.get('/platform-admin/billing/count',headers={'Accept':'application/json'}).status_code,403)
            with Session() as s:pid=s.query(BillingProof).filter_by(invoice_id=bid).first().id
            self.assertEqual(other.get(f'/settings/upgrade/{bid}/proof/{pid}').status_code,404)
        self.assertEqual(self.upload(bid,fields['csrf'],b'%PDF-1.5\n%%EOF').status_code,303)
        self.assertEqual(admin.post(f'/platform-admin/billing/{bid}/review',data=payload,follow_redirects=False).status_code,409)
        with Session() as s:self.assertEqual(s.query(BillingProof).filter_by(invoice_id=bid).count(),2)

if __name__=='__main__':unittest.main()
