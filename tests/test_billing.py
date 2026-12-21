from datetime import date,datetime,timedelta
from types import SimpleNamespace as NS
import unittest,os,json,base64
from unittest.mock import patch, MagicMock
from app import billing as b
from app.permissions import APP_VERSION,PRO_PRICE_IDR

class BillingTests(unittest.TestCase):
    def test_constants_user_provided(self):
        self.assertEqual(APP_VERSION,'3.6.0')
        self.assertEqual(PRO_PRICE_IDR,388000)
        self.assertEqual(b.BANK_DEFAULT,dict(bank_name='BCA',bank_number='7015-888-938',bank_holder='Aneka Cipta Informasi Solusind',notify_email='info@acisindonesia.com'))
    def test_contact_fields(self):
        self.assertEqual(b.whatsapp('0812 3456-7890'),'+6281234567890')
        self.assertEqual(b.whatsapp('+62 812-3456-7890'),'+6281234567890')
        for v in ('','not a phone','12','+00000000000000'):
            with self.assertRaises(ValueError):b.whatsapp(v)
        self.assertEqual(b.required_text(' PT  Contoh ', 'Nama PT',100),'PT Contoh')
        with self.assertRaises(ValueError):b.required_text('','Nama PIC',120)
        with self.assertRaises(ValueError):b.email_address('x@example.com\nBcc:test@domain.com')
        self.assertEqual(b.bank_number('7015-888-938'),'7015-888-938')
    def test_annual_inclusive_and_no_loss_of_active_balance(self):
        today=date(2026,12,19)
        self.assertEqual(b.annual_period('free','',today),(today,date(2027,12,18)))
        self.assertEqual(b.annual_period('pro','2027-12-31',today),(date(2028,1,1),date(2028,12,31)))
        self.assertEqual(b.annual_period('pro','2026-12-18',today),(today,date(2027,12,18)))
        self.assertEqual(b.annual_period('pro','bad',today),(today,date(2027,12,18)))
        self.assertEqual(b.annual_period('free','',date(2028,2,29)),(date(2028,2,29),date(2029,2,28)))
    def test_monthly_and_plan_validation(self):
        today=date(2026,12,20)
        self.assertEqual(b.plan_info('monthly')['amount'],49000)
        self.assertEqual(b.plan_info('annual')['amount'],388000)
        with self.assertRaises(ValueError):b.plan_info('invalid')
        self.assertEqual(b.invoice_plan(NS())['name'],'PRO Tahunan')
        self.assertEqual(b.subscription_period('free','',today,'monthly'),(today,date(2027,1,19)))
        self.assertEqual(b.subscription_period('pro','2027-01-19',today,'monthly'),(date(2027,1,20),date(2027,2,19)))
        self.assertEqual(b.subscription_period('free','',date(2027,1,31),'monthly'),(date(2027,1,31),date(2027,2,28)))
        self.assertEqual(b.subscription_period('free','',date(2028,1,31),'monthly'),(date(2028,1,31),date(2028,2,29)))
        self.assertEqual(b.subscription_period('pro','2026-12-19',today,'monthly'),(today,date(2027,1,19)))
    @patch.dict(os.environ,{'BILLING_FROM_EMAIL':'billing@example.com','BILLING_RESEND_API_KEY':'re_test','BILLING_SMTP_HOST':'smtp.example.com'})
    @patch('app.billing.build_opener')
    def test_resend_request(self,opener):
        response=MagicMock();response.status=200;response.read.return_value=b'{"id":"test-email"}'
        opener.return_value.open.return_value.__enter__.return_value=response
        self.assertEqual(b.email_provider(),'resend')
        self.assertEqual(b.send_email('admin@example.com','Subjek','Isi',('invoice.pdf',b'%PDF'),'billing-1'),'sent')
        args,kwargs=opener.return_value.open.call_args
        request=args[0];self.assertEqual(request.full_url,'https://api.resend.com/emails')
        self.assertEqual(request.get_header('Authorization'),'Bearer re_test')
        self.assertEqual(request.get_header('Idempotency-key'),'billing-1')
        payload=json.loads(request.data);self.assertEqual(payload['to'],['admin@example.com'])
        self.assertEqual(payload['from'],'Aciscounting <billing@example.com>')
        self.assertEqual(base64.b64decode(payload['attachments'][0]['content']),b'%PDF')
        self.assertEqual(kwargs['timeout'],12)
        response.read.return_value=b'{}'
        self.assertEqual(b.send_email('admin@example.com','Subjek','Isi'),'failed')
        opener.return_value.open.side_effect=TimeoutError
        self.assertEqual(b.send_email('admin@example.com','Subjek','Isi'),'failed')
    def test_normalized_reference_and_24h(self):
        self.assertEqual(b.reference('  BCA-2026 123 '),'BCA2026123')
        with self.assertRaises(ValueError):b.reference('abc')
        t=datetime(2026,12,19,3)
        self.assertFalse(b.due_review(t,t+timedelta(hours=23,minutes=59)))
        self.assertTrue(b.due_review(t,t+timedelta(hours=24)))
    def test_proof_signatures_and_limit(self):
        for data,want in [(b'%PDF-1.4\n%%EOF','pdf'),(b'\xff\xd8\xffabc\xff\xd9','jpg'),(b'\x89PNG\r\n\x1a\nxxxIEND','png'),(b'RIFFxxxxWEBPxxxx','webp')]:
            mime,ext,h=b.validate_proof(data);self.assertEqual(ext,want);self.assertEqual(len(h),64);self.assertEqual(b.validate_proof(data)[2],h)
        for bad in (b'',b'<svg>bad</svg>',b'%PDF-1.4',b'\x89PNG\r\n\x1a\n',b'%PDF-1.4'+b'a'*(b.PROOF_MAX)+b'%%EOF'):
            with self.assertRaises(ValueError):b.validate_proof(bad)
    def test_number_and_pdf(self):
        o=NS(number=b.billing_number(date(2026,12,19)),status='awaiting_payment',created_at=datetime(2026,12,19,1),
             company_name='PT Contoh & Partner',pic_name='PIC Uji',whatsapp='+6281234567890',email='test@example.com',amount=388000,
             activation_start=None,activation_end=None,**b.BANK_DEFAULT)
        self.assertTrue(o.number.startswith('ACIS-202612-'))
        data=b.invoice_pdf(o);self.assertEqual(data,b.invoice_pdf(o));self.assertTrue(data.startswith(b'%PDF'));self.assertGreater(len(data),1800)
        try:
            from pypdf import PdfReader
            import io
            text=' '.join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages)
            for field in ('PT Contoh & Partner','PIC Uji','+6281234567890','7015-888-938','Aneka Cipta Informasi Solusind','388.000','24 jam'):
                self.assertIn(field,text)
        except ImportError:pass
        o.billing_cycle='monthly';o.amount=49000
        self.assertTrue(b.invoice_pdf(o).startswith(b'%PDF'))
        o.status='approved';o.activation_start='2026-12-19';o.activation_end='2027-12-18'
        self.assertTrue(b.invoice_pdf(o).startswith(b'%PDF'))
    @patch.dict(os.environ,{'BILLING_SMTP_HOST':'','BILLING_FROM_EMAIL':'','BILLING_RESEND_API_KEY':''})
    def test_email_disabled_no_network(self):
        self.assertFalse(b.smtp_enabled());self.assertFalse(b.email_enabled());self.assertEqual(b.send_email('test@example.com','Invoice','test'),'disabled')
        self.assertEqual(b.smtp_send('test@example.com','Invoice','test'),'disabled')

if __name__=='__main__':unittest.main()
