from types import SimpleNamespace as NS
from decimal import Decimal as D
import json,unittest,asyncio,io
from app.financial_reports import report_model, export_xlsx, export_pdf
from app.party_ledger import party_ledger, party_export_rows

def account(id,code,name,typ,system=None):
    return NS(id=id,code=code,name=name,extra=json.dumps({'type':typ,**({'system_code':system} if system else {})}))
def journal(id,account_id,date,debit=0,credit=0,doc_id=0,memo=''):
    return NS(id=id,account_id=account_id,date=date,debit=D(str(debit)),credit=D(str(credit)),doc_id=doc_id,memo=memo)
def document(id,kind,party_id,number):
    return NS(id=id,kind=kind,party_id=party_id,number=number)
def value(rows,label):
    return next(r['amount'] for r in rows if r['label']==label)
async def export_bytes(response):
    return b''.join([chunk async for chunk in response.body_iterator])

class EquityReportTests(unittest.TestCase):
    def setUp(self):
        self.accounts=[account(1,'1000','Kas','cash'),account(2,'3100','Laba Ditahan','equity','3100'),account(3,'4000','Penjualan','income'),account(4,'6000','Beban','expense')]
        self.entries=[
            journal(1,1,'2024-01-01',32000000),journal(2,2,'2024-01-01',0,32000000),
            journal(3,1,'2025-01-01',2000000),journal(4,3,'2025-01-01',0,2000000),
            journal(5,4,'2025-02-01',550000),journal(6,1,'2025-02-01',0,550000),
            journal(7,1,'2026-01-01',200000),journal(8,3,'2026-01-01',0,200000),
            journal(9,4,'2026-02-01',100000),journal(10,1,'2026-02-01',0,100000)]
    def test_unclosed_prior_profit_merged_into_retained_and_current_equity(self):
        rows,_=report_model('balance',self.accounts,self.entries,[],'0001-01-01','2026-12-19')
        self.assertEqual(value(rows,'Laba Ditahan'),D(33450000))
        self.assertEqual(value(rows,'Laba (Rugi) tahun ini'),D(100000))
        self.assertEqual(value(rows,'Jumlah EKUITAS'),D(33550000))
        self.assertEqual(value(rows,'JUMLAH LIABILITAS DAN EKUITAS'),D(33550000))
        self.assertEqual(value(rows,'SELISIH KESEIMBANGAN'),0)
        self.assertEqual(len([r for r in rows if r.get('code')=='3100']),1)
        self.assertLess(next(i for i,r in enumerate(rows) if r['label']=='Laba (Rugi) tahun ini'),next(i for i,r in enumerate(rows) if r['label']=='Jumlah EKUITAS'))
    def test_manual_closing_same_year_not_double_counted(self):
        self.entries += [journal(11,3,'2025-12-31',2000000),journal(12,4,'2025-12-31',0,550000),journal(13,2,'2025-12-31',0,1450000)]
        rows,_=report_model('balance',self.accounts,self.entries,[],'0001-01-01','2026-12-19')
        self.assertEqual(value(rows,'Laba Ditahan'),D(33450000))
        self.assertEqual(value(rows,'Jumlah EKUITAS'),D(33550000))
    def test_renamed_retained_account_and_current_loss(self):
        self.accounts[1].code='E-9';self.accounts[1].name='Akumulasi Laba'
        self.entries += [journal(11,4,'2026-02-02',200000),journal(12,1,'2026-02-02',0,200000)]
        rows,_=report_model('balance',self.accounts,self.entries,[],'0001-01-01','2026-12-19')
        self.assertEqual(value(rows,'Akumulasi Laba'),D(33450000))
        self.assertEqual(value(rows,'Laba (Rugi) tahun ini'),D(-100000))
        self.assertEqual(value(rows,'Jumlah EKUITAS'),D(33350000))
        self.assertEqual(value(rows,'SELISIH KESEIMBANGAN'),0)
    def test_previous_year_as_of_cutoff(self):
        rows,_=report_model('balance',self.accounts,self.entries,[],'0001-01-01','2025-12-31')
        self.assertEqual(value(rows,'Laba Ditahan'),D(32000000))
        self.assertEqual(value(rows,'Laba (Rugi) tahun ini'),D(1450000))
        self.assertEqual(value(rows,'Jumlah EKUITAS'),D(33450000))

class PartyReportTests(unittest.TestCase):
    def setUp(self):
        self.parties=[NS(id=10,code='S1',name='Pemasok A'),NS(id=20,code='S2',name='Pemasok B')]
        self.accounts=[account(1,'2000','Hutang','payable'),account(2,'2001','Hutang lainnya','payable')]
        self.docs=[document(1,'purchase',10,'PB-1'),document(2,'purchase_payment',10,'PAY-1'),document(3,'journal',None,'JU-1'),document(4,'purchase',20,'PB-2')]
        self.js=[journal(1,1,'2025-12-31',0,100000,1),
                 journal(2,1,'2026-01-02',25000,0,2),
                 journal(3,2,'2026-01-03',0,50000,3),
                 journal(4,1,'2026-01-04',0,20000,4),
                 journal(5,1,'2026-01-05',0,7000,3),
                 journal(6,1,'2027-01-01',0,1000,1)]
    def test_payables_opening_multiple_accounts_and_unassigned(self):
        groups,total=party_ledger('payable',self.accounts,self.parties,self.js,self.docs,{3:10,5:999},'2026-01-01','2026-12-19')
        self.assertEqual([g['name'] for g in groups],['Pemasok A','Pemasok B','Tanpa pemasok'])
        self.assertEqual(groups[0]['opening'],D(100000))
        self.assertEqual(groups[0]['balance'],D(125000))
        self.assertEqual(groups[0]['rows'][0]['balance'],D(75000))
        self.assertEqual(groups[0]['rows'][1]['account'],'2001 — Hutang lainnya')
        self.assertEqual(total['balance'],D(152000))
        self.assertEqual(total['opening']+total['credit']-total['debit'],total['balance'])
    def test_receivable_positive_direction_and_overpayment(self):
        ac=[account(1,'1100','Piutang','receivable')]
        docs=[document(1,'sale',10,'PJ-1'),document(2,'sale_receipt',10,'PAY-1')]
        js=[journal(1,1,'2026-01-01',10000,0,1),journal(2,1,'2026-02-01',0,12000,2)]
        groups,total=party_ledger('receivable',ac,self.parties,js,docs,{},'2026-01-01','2026-12-19')
        self.assertEqual(groups[0]['balance'],D(-2000))
        self.assertEqual(total['balance'],D(-2000))
    def test_export_contains_party_details_and_total(self):
        groups,total=party_ledger('payable',self.accounts,self.parties,self.js,self.docs,{3:10,5:999},'2026-01-01','2026-12-19')
        rows=party_export_rows(groups,total)
        self.assertEqual(rows[-1]['balance'],total['balance'])
        x=export_xlsx('Buku Hutang','Uji','Periode',rows,[],'ledger',filename='payables')
        from openpyxl import load_workbook
        wb=load_workbook(io.BytesIO(asyncio.run(export_bytes(x))))
        text=' '.join(str(c.value) for row in wb.active for c in row if c.value is not None)
        self.assertIn('Pemasok A',text);self.assertIn('TOTAL SELURUH PIHAK',text)
        self.assertIn('payables.xlsx',x.headers['content-disposition'])
        pdf=export_pdf('Buku Hutang','Uji','Periode',rows,[],'ledger',filename='payables')
        self.assertTrue(asyncio.run(export_bytes(pdf)).startswith(b'%PDF'))
        self.assertIn('payables.pdf',pdf.headers['content-disposition'])

if __name__=='__main__':unittest.main()
