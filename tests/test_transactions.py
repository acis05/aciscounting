"""Integration tests using an isolated temporary SQLite database.

Run with dependencies from requirements.txt plus httpx==0.28.1 installed.
Never points to the production DATABASE_URL.
"""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

_dbdir=tempfile.TemporaryDirectory()
os.environ['DATABASE_URL']='sqlite:///'+str(Path(_dbdir.name)/'test.db')
os.environ['COOKIE_SECURE']='false'
from fastapi.testclient import TestClient
from openpyxl import load_workbook, Workbook
from app.main import app, Session, Company, Master, Document, Stock, Journal, JournalParty, IMPORT_DOCUMENT_HEADERS

class TransactionsTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)
        import uuid
        result=self.client.post('/register',data={'name':'Test','email':str(uuid.uuid4())+'@example.com','password':'TestPassword2026','company':'Test'},follow_redirects=False)
        self.assertEqual(result.status_code,303)
        with Session.begin() as s:
            c=s.query(Company).order_by(Company.id.desc()).first()
            c.plan='pro';c.pro_until='2099-12-31';self.cid=c.id
            wh=s.query(Master).filter_by(company_id=c.id,kind='warehouse').first()
            rows=[Master(company_id=c.id,kind='warehouse',code='GD-02',name='Gudang 2'),
                  Master(company_id=c.id,kind='customer',code='C-001',name='Pelanggan'),
                  Master(company_id=c.id,kind='supplier',code='S-001',name='Pemasok'),
                  Master(company_id=c.id,kind='item',code='B-001',name='Barang',extra=json.dumps({'type':'goods'}))]
            s.add_all(rows);s.flush()
            self.wh1=wh.id;self.wh2,self.customer,self.supplier,self.item=[x.id for x in rows]
        result=self.client.post('/settings/cutoff',data={'cutoff_date':'1/1/2026'},follow_redirects=True)
        self.assertEqual(result.status_code,200)
        self.assertIn('berhasil disimpan',result.text)

    def save(self,kind,num,fields,expect=303):
        response=self.client.post('/documents/'+kind,data={'number':num,'date':'19/12/2026',**fields},follow_redirects=False)
        self.assertEqual(response.status_code,expect,response.text)
        if expect!=303:return response
        with Session() as s:
            doc=s.query(Document).filter_by(company_id=self.cid,number=num).one()
            return doc.id

    def post(self,kind,did):
        response=self.client.post(f'/documents/{kind}/{did}/post',follow_redirects=False)
        self.assertEqual(response.status_code,303,response.text)
        with Session() as s:
            entries=s.query(Journal).filter_by(doc_id=did).all()
            self.assertEqual(sum(x.debit for x in entries),sum(x.credit for x in entries))
            self.assertEqual(s.get(Document,did).status,'posted')

    def lines(self,kind):
        return {'party_id':str(self.supplier if kind=='purchase' else self.customer),
                'warehouse_id':'0','item_id[]':[str(self.item)]*2,'line_warehouse_id[]':[str(self.wh1),str(self.wh2)],
                'qty[]':['5','3'] if kind=='purchase' else ['2','1'],'price[]':['100000','100000'],
                'discount[]':['0','0'],'tax_rate[]':['0','0'],'control_account':'2000' if kind=='purchase' else '1100'}

    def test_journal_duplicate_and_edit(self):
        fields={'account[]':['6000','1000'],'debit[]':['120000','0'],'credit[]':['0','120000'],'line_party_id[]':['0','0']}
        did=self.save('journal','JU-1',fields)
        resp=self.save('journal','JU-1',fields,409)
        self.assertIn('sudah digunakan',resp.text)
        resp=self.save('cash_in','JU-1',{'counter_account[]':'4000','counter_amount[]':'50'},409)
        self.assertIn('sudah digunakan',resp.text)
        result=self.client.post(f'/documents/journal/{did}/edit',data={'number':'JU-1','date':'20/12/2026',**fields},follow_redirects=False)
        self.assertEqual(result.status_code,303)
        self.assertIn('Simpan Perubahan',self.client.get('/documents/journal').text)
        self.post('journal',did)

    def test_journal_parties(self):
        with Session.begin() as s:
            p=Master(company_id=self.cid,kind='customer',code='C-002',name='Pelanggan 2')
            s.add(p);s.flush();p2=p.id
        did=self.save('journal','JU-P',{'account[]':['1100','1100','4000'],'debit[]':['100','100','0'],
                 'credit[]':['0','0','200'],'line_party_id[]':[str(self.customer),str(p2),'0']})
        self.post('journal',did)
        with Session() as s:
            ids=[j.id for j in s.query(Journal).filter_by(doc_id=did)]
            self.assertEqual({p.party_id for p in s.query(JournalParty).filter(JournalParty.journal_id.in_(ids))},{self.customer,p2})

    def test_cash_calculated_on_server(self):
        did=self.save('cash_in','KM-1',{'amount':'999','cash_bank_account':'1000','counter_account[]':['4000','4000'],'counter_amount[]':['100000','200000']})
        with Session() as s:
            self.assertEqual(json.loads(s.get(Document,did).payload)['amount'],'300000.00')
        self.post('cash_in',did)

    def test_multi_warehouse_and_settlement(self):
        purchase=self.save('purchase','PB-1',self.lines('purchase'))
        html=self.client.get('/documents/purchase').text
        self.assertIn('Gudang default',html);self.assertIn('line-body',html)
        self.post('purchase',purchase)
        sale=self.save('sale','PJ-1',self.lines('sale'))
        self.post('sale',sale)
        with Session() as s:
            movements=s.query(Stock).filter_by(company_id=self.cid).all()
            self.assertEqual({m.warehouse_id for m in movements},{self.wh1,self.wh2})
            self.assertEqual(sum(m.qty for m in movements if m.warehouse_id==self.wh1),3)
            self.assertEqual(sum(m.qty for m in movements if m.warehouse_id==self.wh2),2)
        for kind,did,party,control in [('sale_receipt',sale,self.customer,'1100'),('purchase_payment',purchase,self.supplier,'2000')]:
            pay=self.save(kind,'PAY-'+kind,{'party_id':str(party),'invoice_id':str(did),'amount':'50000','bank':'1010','control_account':control})
            html=self.client.get('/documents/'+kind).text
            self.assertIn('name="control_account"',html)
            self.post(kind,pay)
        self.assertIn('300.000,00',self.client.get('/reports/receivables').text)
        self.assertIn('800.000,00',self.client.get('/reports/payables').text)

    def test_import_invoice_and_rollback(self):
        for kind in ['sale','purchase']:
            res=self.client.get(f'/documents/{kind}/template.xlsx')
            self.assertEqual(res.status_code,200)
            book=load_workbook(io.BytesIO(res.content))
            self.assertEqual([c.value for c in book.active[1]],IMPORT_DOCUMENT_HEADERS[kind])
            self.assertIn('Petunjuk',book.sheetnames)
            book.close()
            w=Workbook();ws=w.active;ws.append(IMPORT_DOCUMENT_HEADERS[kind])
            values=['IMP-'+kind,'19/12/2026','C-001' if kind=='sale' else 'S-001','B-001','GD-01',1,10000,0,0,'1100' if kind=='sale' else '2000','','kredit','',0,'Test']
            if kind=='sale':values.append('')
            ws.append(values);vs=values.copy();vs[4]='GD-02';ws.append(vs)
            output=io.BytesIO();w.save(output)
            res=self.client.post(f'/documents/{kind}/import',files={'file':('test.xlsx',output.getvalue())},follow_redirects=False)
            self.assertEqual(res.status_code,303,res.text)
            with Session() as s:
                d=s.query(Document).filter_by(company_id=self.cid,number='IMP-'+kind).one()
                self.assertEqual(d.status,'draft')
                self.assertEqual([i['warehouse_id'] for i in json.loads(d.payload)['items']],[self.wh1,self.wh2])
            # Existing number or invalid row must leave all unrelated new invoices unsaved.
            values[0]='NEW-'+kind;ws.append(values);output=io.BytesIO();w.save(output)
            res=self.client.post(f'/documents/{kind}/import',files={'file':('test.xlsx',output.getvalue())},follow_redirects=False)
            self.assertIn(res.status_code,(400,409))
            with Session() as s:self.assertIsNone(s.query(Document).filter_by(company_id=self.cid,number='NEW-'+kind).first())

if __name__=='__main__':
    unittest.main()
