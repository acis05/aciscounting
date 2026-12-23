"""SQLite HTTP regression; requires full requirements.txt and httpx."""
import unittest
import test_transactions as fixture
from test_transactions import Session, Company, Document, Master
from app.main import enforce_document_limit

class QuotaIntegrationTests(unittest.TestCase):
    setUp=fixture.TransactionsTests.setUp
    save=fixture.TransactionsTests.save
    assert_recorded=fixture.TransactionsTests.assert_recorded

    def downgrade(self):
        with Session.begin() as s:
            c=s.get(Company,self.cid);c.plan='free';c.pro_until=''

    def seed_docs(self,kind,count,month='2026-12',cid=None):
        with Session.begin() as s:
            for i in range(count):
                # Legacy drafts count toward quota, but are not posted/replayed.
                s.add(Document(company_id=cid or self.cid,kind=kind,number=f'QUOTA-{kind}-{month}-{i}',date=month+'-01',status='draft',payload='{}'))

    def test_ten_each_master_and_existing_data_still_editable(self):
        self.downgrade()
        for kind in ('item','customer','supplier'):
            with Session.begin() as s:
                for i in range(8):
                    s.add(Master(company_id=self.cid,kind=kind,code=f'Q{i}',name=f'Kuota {i}',extra='{}'))
            r=self.client.post('/masters/'+kind,data={'code':'Q9','name':'Tenth'},follow_redirects=False)
            self.assertEqual(r.status_code,303,r.text)
            r=self.client.post('/masters/'+kind,data={'code':'Q10','name':'Eleventh'},follow_redirects=False)
            self.assertEqual(r.status_code,403,r.text)
            self.assertIn('10 data',r.text)
            with Session() as s:
                obj=s.query(Master).filter_by(company_id=self.cid,kind=kind,code='Q9').one()
                mid=obj.id
            r=self.client.post(f'/masters/{kind}/{mid}/edit',data={'code':'Q9','name':'Edited'},follow_redirects=False)
            self.assertEqual(r.status_code,303,r.text)

    def test_pro_warehouse_and_user_limits(self):
        from uuid import uuid4
        from app.main import User
        # Fixture includes two warehouses. The 10th is accepted, the 11th is blocked.
        for i in range(3,11):
            r=self.client.post('/masters/warehouse',data={'code':f'GD-{i:02d}','name':f'Gudang {i}'},follow_redirects=False)
            self.assertEqual(r.status_code,303,r.text)
        r=self.client.post('/masters/warehouse',data={'code':'GD-11','name':'Gudang 11'},follow_redirects=False)
        self.assertEqual(r.status_code,403,r.text);self.assertIn('Batas PRO 10 gudang',r.text)
        with Session() as s:self.assertEqual(s.query(Master).filter_by(company_id=self.cid,kind='warehouse').count(),10)
        # Three users includes the registering owner.
        for i in range(2,5):
            r=self.client.post('/access/add',data={'name':f'User {i}','email':f'{uuid4()}@example.com','password':'SecurePassword2026','role':'viewer'},follow_redirects=False)
            self.assertEqual(r.status_code,303 if i<=3 else 403,r.text)
            if i==4:self.assertIn('Batas PRO 3 pengguna',r.text)
        with Session() as s:self.assertEqual(s.query(User).filter_by(company_id=self.cid).count(),3)

    def test_free_warehouse_limit_unchanged(self):
        with Session.begin() as s:s.delete(s.get(Master,self.wh2))
        self.downgrade()
        r=self.client.post('/masters/warehouse',data={'code':'GD-02','name':'Gudang 2'},follow_redirects=False)
        self.assertEqual(r.status_code,403,r.text)
        with Session() as s:self.assertEqual(s.query(Master).filter_by(company_id=self.cid,kind='warehouse').count(),1)

    def test_tenant_month_isolation_and_same_month_edit(self):
        # One real journal outside December. Move attempt into a full month must fail.
        fields={'account[]':['6000','1000'],'debit[]':['50','0'],'credit[]':['0','50'],'line_party_id[]':['0','0']}
        old=self.save('journal','QUOTA-NOV',{**fields,'date':'2026-11-15'})
        self.downgrade()
        for kind,n in [('sale',4),('purchase',5),('cash_in',58),('sale_receipt',29),('purchase_payment',3)]:
            self.seed_docs(kind,n)
        with Session.begin() as s:
            other=Company(name='Quota isolation other');s.add(other);s.flush();other_id=other.id
        self.seed_docs('journal',100,cid=other_id)
        with Session() as s:
            enforce_document_limit(s,self.cid,'journal','2026-12-19')
        current=self.save('journal','QUOTA-100',fields)
        r=self.client.post('/documents/purchase_payment',data={'number':'QUOTA-101','date':'2026-12-19'},follow_redirects=False)
        self.assertEqual(r.status_code,403,r.text)
        self.assertIn('total FREE 100',r.text)
        r=self.client.post(f'/documents/journal/{current}/edit',data={'number':'QUOTA-100','date':'2026-12-20',**fields},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        r=self.client.post(f'/documents/journal/{old}/edit',data={'number':'QUOTA-NOV','date':'2026-12-20',**fields},follow_redirects=False)
        self.assertEqual(r.status_code,403,r.text)
        self.assertIn('total FREE 100',r.text)
        self.save('journal','QUOTA-JAN',{**fields,'date':'2027-01-01'})
        with Session.begin() as s:
            c=s.get(Company,self.cid);c.plan='pro';c.pro_until='2099-12-31'
        self.save('journal','QUOTA-PRO-OVER-100',fields)

    def test_independent_invoice_limits_enforced(self):
        self.downgrade()
        self.seed_docs('sale',10)
        with Session() as s:
            enforce_document_limit(s,self.cid,'purchase','2026-12-19')
        self.seed_docs('purchase',10)
        for k in ('sale','purchase'):
            r=self.client.post('/documents/'+k,data={'number':'QUOTA-INVOICE-'+k,'date':'2026-12-19'},follow_redirects=False)
            self.assertEqual(r.status_code,403,r.text)
            self.assertIn('10 faktur/bulan',r.text)

if __name__=='__main__':unittest.main()
