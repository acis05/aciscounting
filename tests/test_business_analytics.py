from types import SimpleNamespace as NS
from decimal import Decimal as D
import json,unittest
from app.business_analytics import invoice_lines,price_intelligence,smart_audit,cash_bridge
from app.permissions import is_allowed,role_matrix,APP_VERSION
from app.financial_reports import report_model

def master(i,code,name,kind='coa',**e):return NS(id=i,code=code,name=name,kind=kind,extra=json.dumps(e))
def account(i,code,name,typ,**e):return master(i,code,name,type=typ,**e)
def item(i,code,name,typ='goods',**e):return master(i,code,name,'item',type=typ,**e)
def party(i,code,name,kind):return master(i,code,name,kind)
def document(i,kind,number,date='2026-12-01',pid=20,items=None,status='posted',**payload):
    if items is not None:payload['items']=items
    return NS(id=i,kind=kind,number=number,date=date,party_id=pid,warehouse_id=30,status=status,payload=json.dumps(payload))
def line(i,qty,price,discount=0,allocated=None,cost=None,wh=30,tax=11):
    x=dict(item_id=i,qty=str(qty),price=str(price),discount=str(discount),warehouse_id=wh,tax_rate=tax)
    if allocated is not None:x['posted_invoice_discount']=str(allocated)
    if cost is not None:x['posted_cost']=str(cost)
    return x
def journal(i,aid,dr=0,cr=0,date='2026-12-01',doc=1):
    return NS(id=i,account_id=aid,debit=D(str(dr)),credit=D(str(cr)),date=date,doc_id=doc,memo='')
def stock(i,iid,wid,q,date='2026-12-01',doc=1,value=0):return NS(id=i,item_id=iid,warehouse_id=wid,qty=D(str(q)),value=D(str(value)),date=date,doc_id=doc)
START='2026-12-01';END='2026-12-31'

class PriceTests(unittest.TestCase):
    def setUp(self):
        self.items=[item(10,'AC','AC'),item(11,'OT','Lainnya')]
        self.sup=[party(20,'S1','Alpha','supplier'),party(21,'S2','Beta','supplier')]
        self.docs=[
            document(1,'purchase','PB-1','2026-12-01',20,[line(10,2,100,10,10),line(11,1,20,0,0)],invoice_discount=10),
            document(2,'purchase','PB-2','2026-12-05',20,[line(10,1,100),line(10,2,130,10,wh=31)]),
            document(3,'purchase','PB-3','2026-12-08',21,[line(10,1,90)]),
            document(4,'purchase_return','RT-1','2026-12-09',21,[line(10,1,90)]),
            document(5,'purchase','DRAFT','2026-12-10',21,[line(10,1,1)],status='draft'),
            document(6,'purchase','FUTURE','2027-01-01',21,[line(10,1,1)]),
            document(7,'purchase','OLD','2026-11-01',21,[line(10,1,1)]),
        ]
        # exact posting allocation: 10 * 190 / 210 = 9.05, remaining .95.
        self.docs[0]=document(1,'purchase','PB-1','2026-12-01',20,[line(10,2,100,10,'9.05'),line(11,1,20,0,'.95')],invoice_discount=10)
    def test_weighted_net_before_ppn_with_discount(self):
        p=price_intelligence(self.docs,self.items,self.sup,10,START,END)
        self.assertEqual(len(p['rows']),3)
        self.assertEqual(p['rows'][2]['net'],D('180.95'))
        self.assertEqual(p['rows'][1]['net'],D(350))
        self.assertEqual(p['rows'][1]['qty'],D(3))
        self.assertEqual(p['stats']['qty'],D(6))
        self.assertEqual(p['stats']['average'],D('620.95')/6)
        self.assertEqual(p['stats']['latest'],D(90))
        self.assertEqual(p['stats']['best']['supplier_id'],21)
        a=next(r for r in p['suppliers'] if r['supplier_id']==20)
        self.assertEqual(a['latest'],D(350)/3)
        self.assertEqual(a['average'],D('530.95')/5)
        self.assertGreater(a['change'],0)
    def test_supplier_filter_and_exclude_edited_invoice(self):
        p=price_intelligence(self.docs,self.items,self.sup,10,START,END,supplier_id=20,exclude_id=2)
        self.assertEqual([r['doc_id'] for r in p['rows']],[1])
        self.assertIsNone(p['suppliers'][0]['change'])
    def test_missing_persisted_discount_reconstructed_and_invalid_skipped(self):
        d=document(1,'purchase','LEGACY',items=[line(10,1,100),line(11,1,100)],invoice_discount=10)
        bad=document(2,'purchase','INVALID',items=[line(10,0,100)])
        result=price_intelligence([d,bad],self.items,self.sup,10,START,END)
        self.assertEqual(result['rows'][0]['net'],D(95))
        self.assertEqual(result['skipped'][0]['number'],'INVALID')
    def test_unknown_supplier_and_zero_prices(self):
        d=document(1,'purchase','PB',pid=999,items=[line(10,2,0)])
        result=price_intelligence([d],self.items,self.sup,10,START,END)
        self.assertEqual(result['stats']['latest'],0)
        self.assertIsNone(result['stats']['best'])
        self.assertEqual(result['suppliers'][0]['supplier_id'],0)
    def test_rejects_corrupt_stored_discount(self):
        bad=document(1,'purchase','BAD',items=[line(10,1,100,0,4)],invoice_discount=5)
        with self.assertRaises(ValueError):invoice_lines(bad)

class AuditTests(unittest.TestCase):
    def test_all_rules_with_references_and_period(self):
        a=[account(1,'1000','Kas','cash'),account(2,'1100','Piutang','receivable'),account(3,'2000','Hutang','payable'),account(4,'4000','Penjualan','income')]
        ims=[item(10,'AC','AC'),item(11,'SV','Jasa','service')]
        ws=[master(30,'G','Gudang','warehouse')]
        ps=[party(20,'P','Pelanggan','customer'),party(21,'S','Pemasok','supplier')]
        ds=[document(1,'sale','PJ-A',items=[line(10,2,50,cost=120),line(11,1,10)]),
            document(2,'sale','PJ-B',items=[line(11,1,10),line(10,2,50,cost=120)]),
            document(3,'sale','PJ-C',items=[line(10,1,60)]),
            document(4,'journal','JU-1',pid=None),
            document(5,'purchase','DRAFT',pid=21,items=[line(10,1,30)],status='draft'),
            document(6,'sale','FUTURE','2027-01-01',items=[line(10,2,50,cost=999)]),
            document(7,'sale','OLDER','2026-11-01',items=[line(10,1,10,cost=20)])]
        js=[journal(1,2,110,doc=1),journal(2,4,cr=110,doc=1),journal(3,1,cr=500,doc=4),
            journal(4,3,500,doc=4),journal(5,2,10,doc=4),
            journal(6,1,999,date='2027-01-01',doc=6)]
        st=[stock(1,10,30,1,'2026-11-01'),stock(2,10,30,-2),stock(3,10,30,99,'2027-01-01')]
        r=smart_audit(a,ims,ws,ps,ds,js,st,{1:20,4:21,5:21},START,END)
        groups={g['key']:g for g in r['groups']}
        self.assertEqual(len(groups['duplicate']['rows']),1)
        self.assertEqual([x['number'] for x in groups['duplicate']['rows'][0]['references']],['PJ-A','PJ-B'])
        self.assertEqual([l['value'] for l in groups['loss']['rows']],[D(-20),D(-20)])
        self.assertEqual(len(groups['cost']['rows']),1)
        self.assertEqual(groups['stock']['rows'][0]['qty'],D(-1))
        self.assertEqual(groups['cash']['rows'][0]['value'],D(-500))
        self.assertEqual(len(groups['party']['rows']),1)
        self.assertEqual(groups['party']['rows'][0]['number'],'JU-1')
        self.assertEqual(len(groups['legacy']['rows']),1)
        self.assertTrue(any('Selisih debit' in x['detail'] for x in groups['journal']['rows']))
        self.assertEqual(r['posted'],4)
        self.assertEqual(r['passed'],0)
    def test_clean_data_and_legacy_valid_party_fallback(self):
        a=[account(1,'1100','Piutang','receivable'),account(2,'4000','Penjualan','income')]
        ps=[party(20,'P','Pelanggan','customer')];d=document(1,'sale','PJ',items=[line(10,1,100,cost=40)])
        r=smart_audit(a,[item(10,'AC','AC')],[],ps,[d],[journal(1,1,100),journal(2,2,cr=100)],[],{},START,END)
        self.assertEqual(r['findings'],0);self.assertEqual(r['checks'],r['passed'])
        empty=smart_audit([],[],[],[],[],[],[],{},START,END)
        self.assertFalse(empty['has_data'])
    def test_same_total_different_item_not_duplicate(self):
        ds=[document(1,'purchase','PB1',items=[line(10,1,100)]),document(2,'purchase','PB2',items=[line(11,1,100)])]
        r=smart_audit([],[],[],[],ds,[],[],{},START,END)
        self.assertFalse(r['groups'][0]['rows'])

class CashTests(unittest.TestCase):
    def setUp(self):
        self.a=[account(1,'1000','Kas','cash'),account(2,'1010','Bank','bank'),account(3,'1100','Piutang','receivable'),
                account(4,'1250','Stok','asset'),account(5,'2000','Hutang','payable'),account(6,'4000','Penjualan','income'),
                account(7,'5000','HPP','cogs'),account(8,'6000','Beban','expense'),account(9,'3000','Modal','equity'),
                account(10,'1590','Akumulasi penyusutan','contra_asset'),account(11,'2100','Pinjaman','liability')]
        self.i=[item(10,'AC','AC',inventory_account='1250')]
        self.j=[journal(1,1,1000,date='2026-11-01'),journal(2,9,cr=1000,date='2026-11-01'),
                journal(3,3,500),journal(4,6,cr=500),# sale on credit
                journal(5,4,150),journal(6,5,cr=150),# credit stock purchase
                journal(7,7,80),journal(8,4,cr=80),# COGS
                journal(9,8,20),journal(10,10,cr=20),# depreciation
                journal(11,2,250),journal(12,3,cr=250),# receipt
                journal(13,5,50),journal(14,1,cr=50),# payment
                journal(15,9,30),journal(16,1,cr=30),# withdrawal
                journal(17,1,40),journal(18,2,cr=40),# internal transfer
                journal(19,11,10),journal(20,1,cr=10),# loan principal
                journal(21,1,999,date='2027-01-01'),journal(22,6,cr=999,date='2027-01-01')]
    def test_bridge_exact_and_profit_matches_existing(self):
        b=cash_bridge(self.a,self.i,self.j,START,END)
        self.assertEqual(b['opening'],D(1000));self.assertEqual(b['profit'],D(400))
        self.assertEqual(b['change'],D(160));self.assertEqual(b['closing'],D(1160))
        g={g['key']:g['value'] for g in b['groups']}
        self.assertEqual(g['receivables'],D(-250));self.assertEqual(g['inventory'],D(-70))
        self.assertEqual(g['payables'],D(100));self.assertEqual(g['contra_assets'],D(20))
        self.assertEqual(g['equity'],D(-30));self.assertEqual(g['liabilities'],D(-10))
        self.assertEqual(b['gap'],0)
        rows,_=report_model('profit',self.a,self.j,[],START,END)
        self.assertEqual(next(r['amount'] for r in rows if r['label']=='LABA (RUGI) PERIODE BERJALAN'),b['profit'])
        self.assertEqual(sum((r['closing'] for r in b['cash_rows']),D(0)),b['closing'])
    def test_unbalanced_gap_not_hidden_and_unknown_account_shown(self):
        b=cash_bridge(self.a,[],[journal(1,1,100),journal(2,999,cr=80)],START,END)
        self.assertEqual(b['gap'],20)
        self.assertEqual(next(g['value'] for g in b['groups'] if g['key']=='other'),80)
    def test_only_opening_and_zero_period(self):
        b=cash_bridge(self.a,[],self.j[:2],START,END)
        self.assertEqual(b['opening'],1000);self.assertEqual(b['closing'],1000)
        self.assertEqual(b['change'],0);self.assertFalse(b['has_data'])

class AccessTests(unittest.TestCase):
    def test_new_modules_default_grants_and_explicit_override(self):
        self.assertEqual(APP_VERSION,'3.7.1')
        audit='reports/smart_audit';price='reports/price_intelligence';cash='reports/cash_explanation'
        self.assertTrue(is_allowed('owner',{},audit))
        self.assertTrue(is_allowed('accounting',{},cash))
        self.assertTrue(is_allowed('purchasing',{},price))
        self.assertFalse(is_allowed('purchasing',{},cash))
        self.assertFalse(is_allowed('sales',{},audit))
        self.assertFalse(is_allowed('viewer',{},price))
        self.assertTrue(is_allowed('viewer',{(price,'view'):True},price))
        self.assertFalse(is_allowed('admin',{(audit,'view'):False},audit))
        self.assertFalse(is_allowed('accounting',{},cash,'edit'))
        self.assertFalse(is_allowed('admin',{('reports','read'):False},audit))
        self.assertIn((price,'view'),role_matrix('admin',{}))

if __name__=='__main__':unittest.main()
