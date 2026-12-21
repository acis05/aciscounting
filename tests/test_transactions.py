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
        result=self.client.post('/register',data={'name':'Test','email':str(uuid.uuid4())+'@example.com','password':'TestPassword2026','company':'Test','whatsapp':'081234567890'},follow_redirects=False)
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
            did=doc.id
        self.assert_recorded(kind,did)
        return did

    def assert_recorded(self,kind,did):
        with Session() as s:
            entries=s.query(Journal).filter_by(doc_id=did).all()
            self.assertEqual(sum(x.debit for x in entries),sum(x.credit for x in entries))
            if kind not in ('transfer','adjust'):self.assertTrue(entries)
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
        self.assert_recorded('journal',did)

    def test_journal_parties(self):
        with Session.begin() as s:
            p=Master(company_id=self.cid,kind='customer',code='C-002',name='Pelanggan 2')
            s.add(p);s.flush();p2=p.id
        did=self.save('journal','JU-P',{'account[]':['1100','1100','4000'],'debit[]':['100','100','0'],
                 'credit[]':['0','0','200'],'line_party_id[]':[str(self.customer),str(p2),'0']})
        self.assert_recorded('journal',did)
        with Session() as s:
            ids=[j.id for j in s.query(Journal).filter_by(doc_id=did)]
            self.assertEqual({p.party_id for p in s.query(JournalParty).filter(JournalParty.journal_id.in_(ids))},{self.customer,p2})

    def test_cash_calculated_on_server(self):
        did=self.save('cash_in','KM-1',{'amount':'999','cash_bank_account':'1000','counter_account[]':['4000','4000'],'counter_amount[]':['100000','200000']})
        with Session() as s:
            self.assertEqual(json.loads(s.get(Document,did).payload)['amount'],'300000.00')
        self.assert_recorded('cash_in',did)

    def test_multi_warehouse_and_settlement(self):
        purchase=self.save('purchase','PB-1',self.lines('purchase'))
        html=self.client.get('/documents/purchase').text
        self.assertIn('Gudang default',html);self.assertIn('line-body',html)
        self.assert_recorded('purchase',purchase)
        sale=self.save('sale','PJ-1',self.lines('sale'))
        self.assert_recorded('sale',sale)
        with Session() as s:
            movements=s.query(Stock).filter_by(company_id=self.cid).all()
            self.assertEqual({m.warehouse_id for m in movements},{self.wh1,self.wh2})
            self.assertEqual(sum(m.qty for m in movements if m.warehouse_id==self.wh1),3)
            self.assertEqual(sum(m.qty for m in movements if m.warehouse_id==self.wh2),2)
        for kind,did,party,control in [('sale_receipt',sale,self.customer,'1100'),('purchase_payment',purchase,self.supplier,'2000')]:
            pay=self.save(kind,'PAY-'+kind,{'party_id':str(party),'invoice_id':str(did),'amount':'50000','bank':'1010','control_account':control})
            html=self.client.get('/documents/'+kind).text
            self.assertIn('name="control_account"',html)
            self.assert_recorded(kind,pay)
        self.assertIn('300.000,00',self.client.get('/reports/receivables').text)
        self.assertIn('800.000,00',self.client.get('/reports/payables').text)

    def test_import_invoice_and_rollback(self):
        for kind in ['purchase','sale']:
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
                self.assertEqual(d.status,'posted')
                self.assertGreater(s.query(Journal).filter_by(doc_id=d.id).count(),0)
                self.assertEqual([i['warehouse_id'] for i in json.loads(d.payload)['items']],[self.wh1,self.wh2])
            # Existing number or invalid row must leave all unrelated new invoices unsaved.
            values[0]='NEW-'+kind;ws.append(values);output=io.BytesIO();w.save(output)
            res=self.client.post(f'/documents/{kind}/import',files={'file':('test.xlsx',output.getvalue())},follow_redirects=False)
            self.assertIn(res.status_code,(400,409))
            with Session() as s:self.assertIsNone(s.query(Document).filter_by(company_id=self.cid,number='NEW-'+kind).first())

    def test_invalid_create_and_invalid_edit_atomic(self):
        fields={'account[]':['6000','1000'],'debit[]':['1000','0'],'credit[]':['0','1000'],'line_party_id[]':['0','0']}
        bad={**fields,'credit[]':['0','999']}
        self.save('journal','JU-BAD',bad,400)
        with Session() as s:self.assertIsNone(s.query(Document).filter_by(company_id=self.cid,number='JU-BAD').first())
        did=self.save('journal','JU-SAFE',fields)
        with Session() as s:
            before=[(j.id,j.debit,j.credit) for j in s.query(Journal).filter_by(doc_id=did).order_by(Journal.id)]
        r=self.client.post(f'/documents/journal/{did}/edit',data={'number':'JU-CHANGED','date':'19/12/2026',**bad},follow_redirects=False)
        self.assertEqual(r.status_code,400)
        with Session() as s:
            self.assertEqual(s.get(Document,did).number,'JU-SAFE')
            self.assertEqual(s.get(Document,did).status,'posted')
            self.assertEqual(before,[(j.id,j.debit,j.credit) for j in s.query(Journal).filter_by(doc_id=did).order_by(Journal.id)])
        new={**fields,'debit[]':['2000','0'],'credit[]':['0','2000']}
        r=self.client.post(f'/documents/journal/{did}/edit',data={'number':'JU-SAFE','date':'19/12/2026',**new},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        self.assert_recorded('journal',did)
        with Session() as s:
            self.assertEqual(sum(j.debit for j in s.query(Journal).filter_by(doc_id=did)),2000)
        for endpoint in ('post','reopen'):
            self.assertEqual(self.client.post(f'/documents/journal/{did}/{endpoint}',follow_redirects=False).status_code,410)
        r=self.client.post(f'/documents/journal/{did}/delete',follow_redirects=False)
        self.assertEqual(r.status_code,303)
        with Session() as s:
            self.assertIsNone(s.get(Document,did))
            self.assertEqual(s.query(Journal).filter_by(doc_id=did).count(),0)

    def test_legacy_pending_only_records_after_save(self):
        fields={'account[]':['6000','1000'],'debit[]':['200','0'],'credit[]':['0','200'],'line_party_id[]':['0','0']}
        with Session.begin() as s:
            doc=Document(company_id=self.cid,kind='journal',number='JU-OLD',date='2026-12-19',status='draft',payload=json.dumps({'entries':[{'account':'6000','debit':'200','credit':'0','party_id':0},{'account':'1000','debit':'0','credit':'200','party_id':0}]}))
            s.add(doc);s.flush();did=doc.id
        html=self.client.get('/documents/journal').text
        self.assertIn('belum tercatat',html)
        with Session() as s:self.assertEqual(s.get(Document,did).status,'draft')
        r=self.client.post(f'/documents/journal/{did}/edit',data={'number':'JU-OLD','date':'19/12/2026',**fields},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        self.assert_recorded('journal',did)

    def test_edit_full_settlement(self):
        self.save('purchase','PB-1',self.lines('purchase'))
        sid=self.save('sale','PJ-1',self.lines('sale'))
        fields={'party_id':str(self.customer),'invoice_id':str(sid),'amount':'300000','bank':'1010','control_account':'1100'}
        pid=self.save('sale_receipt','LUNAS',fields)
        html=self.client.get('/documents/sale_receipt').text
        self.assertIn('PJ-1',html)
        r=self.client.post(f'/documents/sale_receipt/{pid}/edit',data={'number':'LUNAS','date':'19/12/2026',**fields},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        self.assert_recorded('sale_receipt',pid)
        # Overpayment must fail while leaving prior payment intact.
        r=self.client.post(f'/documents/sale_receipt/{pid}/edit',data={'number':'LUNAS','date':'19/12/2026',**fields,'amount':'300001'},follow_redirects=False)
        self.assertEqual(r.status_code,400)
        with Session() as s:
            self.assertEqual(json.loads(s.get(Document,pid).payload)['amount'],'300000.00')
            self.assertEqual(s.get(Document,pid).status,'posted')

    def test_import_rolls_back_after_first_recorded_row(self):
        self.save('purchase','PB-STOCK',self.lines('purchase'))
        w=Workbook();ws=w.active;ws.append(IMPORT_DOCUMENT_HEADERS['sale'])
        row=['OK','19/12/2026','C-001','B-001','GD-01',1,10000,0,0,'1100','','kredit','',0,'','']
        ws.append(row);bad=row.copy();bad[0]='NOT-ENOUGH';bad[5]=10000;ws.append(bad)
        out=io.BytesIO();w.save(out)
        with Session() as s:
            before=s.query(Stock).filter_by(company_id=self.cid).count()
        r=self.client.post('/documents/sale/import',files={'file':('batch.xlsx',out.getvalue())},follow_redirects=False)
        self.assertEqual(r.status_code,400,r.text)
        with Session() as s:
            self.assertIsNone(s.query(Document).filter_by(company_id=self.cid,number='OK').first())
            self.assertIsNone(s.query(Document).filter_by(company_id=self.cid,number='NOT-ENOUGH').first())
            self.assertEqual(s.query(Stock).filter_by(company_id=self.cid).count(),before)

    def test_no_stock_sale_fails_without_document(self):
        self.save('sale','NO-STOCK',self.lines('sale'),400)
        with Session() as s:
            self.assertEqual(s.query(Document).filter_by(company_id=self.cid).count(),0)
            self.assertEqual(s.query(Journal).filter_by(company_id=self.cid).count(),0)

    def test_edit_old_purchase_recalculates_sale_cost_and_stock(self):
        purchase=self.save('purchase','PB-OLD',{**self.lines('purchase'),'date':'2026-12-10'})
        sale=self.save('sale','PJ-LATER',{**self.lines('sale'),'date':'2026-12-12'})
        payment=self.save('purchase_payment','PAY-OLD',{'party_id':str(self.supplier),'invoice_id':str(purchase),'amount':'100000','bank':'1010','control_account':'2000','date':'2026-12-13'})
        fields={**self.lines('purchase'),'price[]':['150000','150000']}
        r=self.client.post(f'/documents/purchase/{purchase}/edit',data={'number':'PB-OLD','date':'2026-12-09',**fields},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        with Session() as db:
            self.assertEqual(db.get(Document,purchase).date,'2026-12-09')
            self.assertEqual(db.get(Document,payment).status,'posted')
            sales=json.loads(db.get(Document,sale).payload)
            self.assertEqual(sum(float(x['posted_cost']) for x in sales['items']),450000)
            self.assertEqual(sum(x.value for x in db.query(Stock).filter_by(company_id=self.cid)),750000)
            self.assertEqual(sum(x.qty for x in db.query(Stock).filter_by(company_id=self.cid)),5)
            self.assertEqual(db.query(Journal).filter_by(doc_id=payment).count(),2)
        self.assert_recorded('sale',sale)
        self.assert_recorded('purchase',purchase)

    def test_edit_old_sale_after_new_purchase_and_rollback_if_negative(self):
        p=self.save('purchase','PB-1',{**self.lines('purchase'),'date':'2026-12-10'})
        sale=self.save('sale','PJ-1',{**self.lines('sale'),'date':'2026-12-12'})
        self.save('purchase','PB-2',{**self.lines('purchase'),'price[]':['200000','200000'],'date':'2026-12-14'})
        fields={**self.lines('sale'),'qty[]':['3','2']}
        r=self.client.post(f'/documents/sale/{sale}/edit',data={'number':'PJ-1','date':'2026-12-11',**fields},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        with Session() as db:
            self.assertEqual(sum(float(x['posted_cost']) for x in json.loads(db.get(Document,sale).payload)['items']),500000)
            before=[(x.id,x.doc_id,x.qty,x.value) for x in db.query(Stock).filter_by(company_id=self.cid).order_by(Stock.id)]
        # Future stock must not make an impossible historical sale valid.
        r=self.client.post(f'/documents/sale/{sale}/edit',data={'number':'PJ-1','date':'2026-12-11',**fields,'qty[]':['6','2']},follow_redirects=False)
        self.assertEqual(r.status_code,400,r.text)
        with Session() as db:
            self.assertEqual(before,[(x.id,x.doc_id,x.qty,x.value) for x in db.query(Stock).filter_by(company_id=self.cid).order_by(Stock.id)])

    def test_cutoff_can_move_without_rewriting_history(self):
        p=self.save('purchase','PB-HISTORY',{**self.lines('purchase'),'date':'2026-12-10'})
        with Session() as db:
            before=[(x.id,x.date,x.qty,x.value) for x in db.query(Stock).filter_by(doc_id=p)]
        r=self.client.post('/settings/cutoff',data={'cutoff_date':'2026-12-20'},follow_redirects=True)
        self.assertEqual(r.status_code,200,r.text)
        self.assertIn('berhasil disimpan',r.text)
        with Session() as db:
            self.assertEqual(db.get(Company,self.cid).cutoff_date,'2026-12-20')
            self.assertEqual(db.get(Document,p).date,'2026-12-10')
            self.assertEqual(before,[(x.id,x.date,x.qty,x.value) for x in db.query(Stock).filter_by(doc_id=p)])
        self.save('sale','PJ-HISTORY',{**self.lines('sale'),'date':'2026-12-11'})
        r=self.client.post(f'/documents/purchase/{p}/edit',data={'number':'PB-HISTORY','date':'2026-12-09',**self.lines('purchase')},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)

    def test_backdated_purchase_recalculates_later_sale(self):
        self.save('purchase','PB-FIRST',{**self.lines('purchase'),'date':'2026-12-10'})
        sale=self.save('sale','PJ-LATER',{**self.lines('sale'),'date':'2026-12-12'})
        self.save('purchase','PB-BACK',{**self.lines('purchase'),'date':'2026-12-11','price[]':['200000','200000']})
        with Session() as db:
            self.assertEqual(sum(float(x['posted_cost']) for x in json.loads(db.get(Document,sale).payload)['items']),450000)

    def test_paid_invoice_cannot_be_reduced_below_payment(self):
        purchase=self.save('purchase','PB-PAID',{**self.lines('purchase'),'date':'2026-12-10'})
        self.save('purchase_payment','PAY-PAID',{'party_id':str(self.supplier),'invoice_id':str(purchase),'amount':'800000','bank':'1010','control_account':'2000','date':'2026-12-11'})
        r=self.client.post(f'/documents/purchase/{purchase}/edit',data={'number':'PB-PAID','date':'2026-12-10',**self.lines('purchase'),'price[]':['90000','90000']},follow_redirects=False)
        self.assertEqual(r.status_code,400,r.text)
        with Session() as db:
            self.assertEqual(json.loads(db.get(Document,purchase).payload)['amount'],'800000.00')

    def test_fractional_qty_and_long_amount_are_preserved(self):
        # Browser submits locale-formatted fields as canonical decimal strings.
        fields={**self.lines('purchase'),'qty[]':['9.1250','0.0001'],'price[]':['1250000.50','2500000.25']}
        did=self.save('purchase','NUMERIC-FORM',fields)
        with Session() as db:
            doc=db.get(Document,did)
            items=json.loads(doc.payload)['items']
            from decimal import Decimal
            self.assertEqual(Decimal(items[0]['qty']),Decimal('9.1250'))
            self.assertEqual(Decimal(items[1]['qty']),Decimal('0.0001'))
            self.assertEqual(Decimal(items[0]['price']),Decimal('1250000.50'))
        html=self.client.get('/documents/purchase').text
        self.assertIn('9,125 ×',html)
        self.assertIn('0,0001 ×',html)


if __name__=='__main__':
    unittest.main()
