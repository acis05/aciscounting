"""HTTP regression: new PRO features, quotas, safe reconciliation and exports."""
import io, re, unittest
from decimal import Decimal
from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
import test_transactions as fixture
from test_transactions import Session, Company, Master, Journal, Document
from app.main import BankStatementRow, enforce_document_limit
from app.bank_reconciliation import HEADERS

class ProFeatures(unittest.TestCase):
    setUp=fixture.TransactionsTests.setUp
    save=fixture.TransactionsTests.save
    assert_recorded=fixture.TransactionsTests.assert_recorded
    lines=fixture.TransactionsTests.lines
    path='/reports/bank_reconciliation'
    def bank_account(self):
        with Session() as s:return s.query(Master).filter_by(company_id=self.cid,kind='coa',code='1010').one().id
    def csrf(self):
        r=self.client.get(self.path,params={'start':'2026-12-01','end':'2026-12-31'})
        self.assertEqual(r.status_code,200,r.text)
        return re.search(r'name="csrf" value="([^"]+)"',r.text)[1]
    def upload(self,token,aid,rows):
        wb=Workbook();ws=wb.active;ws.append(HEADERS)
        for r in rows:ws.append(r)
        f=io.BytesIO();wb.save(f)
        return self.client.post(self.path+'/import',data={'csrf':token,'account_id':aid},files={'file':('bank.xlsx',f.getvalue(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')},follow_redirects=False)
    def test_reconcile_and_stale_after_edit(self):
        aid=self.bank_account()
        did=self.save('cash_in','BANK-MUTASI',{'cash_bank_account':'1010','counter_account[]':'4000','counter_amount[]':'150000'})
        token=self.csrf();rows=[['2026-12-19','Transfer pelanggan','REF-1',150000,0]]
        r=self.upload(token,aid,rows);self.assertEqual(r.status_code,303,r.text)
        self.assertEqual(self.upload(token,aid,rows).status_code,400)
        with Session() as s:
            row=s.query(BankStatementRow).filter_by(company_id=self.cid).one();rid=row.id
            count=s.query(Journal).filter_by(company_id=self.cid).count()
        p={'account_id':aid,'start':'2026-12-01','end':'2026-12-31'}
        html=self.client.get(self.path,params=p).text
        self.assertIn('1 saran cocok',html);self.assertIn('BANK-MUTASI',html)
        r=self.client.post(f'{self.path}/{rid}/match',data={'csrf':token,'doc_id':did,**p},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        with Session() as s:self.assertEqual(s.query(Journal).filter_by(company_id=self.cid).count(),count)
        self.assertIn('Cocok: BANK-MUTASI',self.client.get(self.path,params=p).text)
        r=self.client.post(f'/documents/cash_in/{did}/edit',data={'number':'BANK-MUTASI','date':'19/12/2026','cash_bank_account':'1010','counter_account[]':'4000','counter_amount[]':'170000'},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        self.assertIn('Perlu cek ulang',self.client.get(self.path,params=p).text)
        self.assertEqual(self.client.post(f'{self.path}/{rid}/unmatch',data={'csrf':'bad',**p}).status_code,403)
        self.assertEqual(self.client.post(f'{self.path}/{rid}/unmatch',data={'csrf':token,**p},follow_redirects=False).status_code,303)
    def test_detail_and_exports(self):
        self.save('purchase','DETAIL-PB',self.lines('purchase'))
        self.save('sale','DETAIL-PJ',self.lines('sale'))
        for name in ('stock_detail','valuation_detail'):
            url='/reports/'+name;p={'start':'2026-12-01','end':'2026-12-31','item_id':self.item}
            r=self.client.get(url,params=p);self.assertEqual(r.status_code,200,r.text)
            self.assertIn('DETAIL-PB',r.text);self.assertIn('DETAIL-PJ',r.text);self.assertIn('Saldo akhir',r.text)
            result=self.client.get(url,params={**p,'format':'xlsx'});self.assertEqual(result.status_code,200,result.text[:300])
            wb=load_workbook(io.BytesIO(result.content));rows=list(wb.active.values)
            closing=[r for r in rows if r[3]=='Saldo akhir']
            self.assertEqual(sum(r[7] for r in closing),5)
            if name=='valuation_detail':self.assertEqual(closing[0][10],500000)
            pdf=self.client.get(url,params={**p,'format':'pdf'});self.assertEqual(pdf.status_code,200);self.assertTrue(pdf.content.startswith(b'%PDF'))
    def test_free_block_and_tenant(self):
        aid=self.bank_account();token=self.csrf()
        with Session.begin() as s:
            c=Company(name='Other');s.add(c);s.flush()
            a=Master(company_id=c.id,kind='coa',name='Other bank',code='B',extra='{"type":"bank"}');s.add(a);s.flush();other=a.id
        self.assertEqual(self.client.get(self.path,params={'account_id':other}).status_code,404)
        with Session.begin() as s:
            c=s.get(Company,self.cid);c.plan='free';c.pro_until=''
        for name in ('valuation_detail','bank_reconciliation'):
            self.assertEqual(self.client.get('/reports/'+name).status_code,403)
        self.assertEqual(self.upload(token,aid,[['2026-12-19','X','',1,0]]).status_code,403)
        report=self.client.get('/reports/stock_detail')
        self.assertEqual(report.status_code,200,report.text)
        self.assertIn('href="/reports/stock_detail"',report.text)
        self.assertNotIn('Rincian Mutasi Stok (PRO)',report.text)
        self.assertIn('↓ Excel (PRO)',report.text)
        self.assertIn('↓ PDF (PRO)',report.text)
        for fmt in ('xlsx','pdf'):
            self.assertEqual(self.client.get('/reports/stock_detail?format='+fmt).status_code,403)
        self.assertIn('Smart Bank Reconciliation (PRO)',self.client.get('/').text)
    def test_free_can_view_stock_movements(self):
        with Session.begin() as s:
            s.delete(s.get(Master,self.wh2))
            c=s.get(Company,self.cid);c.plan='free';c.pro_until=''
        fields=self.lines('purchase')
        fields.update({'item_id[]':[str(self.item)],'line_warehouse_id[]':[str(self.wh1)],'qty[]':['5'],'price[]':['100000'],'discount[]':['0'],'tax_rate[]':['0']})
        self.save('purchase','FREE-STOCK-PB',fields)
        r=self.client.get('/reports/stock_detail',params={'start':'2026-12-01','end':'2026-12-31','item_id':self.item,'warehouse_id':self.wh1})
        self.assertEqual(r.status_code,200,r.text)
        self.assertIn('FREE-STOCK-PB',r.text);self.assertIn('Saldo akhir',r.text)
        self.assertIn('↓ Excel (PRO)',r.text);self.assertNotIn('Nilai saldo',r.text)

    def test_pro_quota_combined(self):
        with Session.begin() as s:
            s.add_all([Document(company_id=self.cid,kind='sale' if i<1000 else 'purchase',number=f'Q{i}',date='2026-12-01',status='draft') for i in range(1999)])
        with Session.begin() as s:
            enforce_document_limit(s,self.cid,'sale','2026-12-19')
            s.add(Document(company_id=self.cid,kind='purchase',number='Q-LAST',date='2026-12-02',status='draft'))
        with Session() as s:
            for k in ('sale','purchase'):
                with self.assertRaises(HTTPException) as e:enforce_document_limit(s,self.cid,k,'2026-12-19')
                self.assertEqual(e.exception.status_code,403)
            enforce_document_limit(s,self.cid,'sale','2027-01-01')
            enforce_document_limit(s,self.cid,'journal','2026-12-19')

if __name__=='__main__':unittest.main()
