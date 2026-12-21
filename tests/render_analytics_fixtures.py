"""Render the actual three analysis templates without a database (Jinja2 required)."""
from pathlib import Path
from types import SimpleNamespace as NS
from decimal import Decimal
import json,sys
from jinja2 import Environment,FileSystemLoader,select_autoescape
from app.validation import format_quantity
from app.business_analytics import smart_audit,price_intelligence,cash_bridge
D=Decimal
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



root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]) if len(sys.argv)>1 else None
if out:out.mkdir(parents=True,exist_ok=True)
env=Environment(loader=FileSystemLoader(root/'app/templates'),autoescape=select_autoescape(['html']))
env.filters.update(from_json=lambda v:json.loads(v or '{}'),qtyfmt=format_quantity,decimal_amount=lambda v:Decimal(str(v)))
def cash(v):return 'Rp '+f'{Decimal(str(v)):,.2f}'.replace(',','_').replace('.',',').replace('_','.')
accounts=[account(1,'1000','Kas','cash'),account(2,'1100','Piutang','receivable'),account(3,'2000','Hutang','payable'),account(4,'4000','Penjualan','income'),account(5,'1200','Persediaan','asset'),account(6,'5000','HPP','cogs')]
items=[item(10,'B-01','AC Toshiba')]
parties=[party(20,'C1','Pelanggan Alfa','customer'),party(21,'S1','Pemasok Beta','supplier')]
warehouses=[master(30,'GD1','Gudang Utama','warehouse')]
docs=[document(1,'purchase','PB-1',pid=21,items=[line(10,10,1000000)]),document(2,'purchase','PB-2',pid=21,items=[line(10,10,1000000)]),
      document(3,'sale','PJ-1',items=[line(10,1,500000,cost=1000000)]),
      document(4,'journal','JU-1',pid=None)]
js=[journal(1,5,10000000,doc=1),journal(2,3,cr=10000000,doc=1),journal(3,5,10000000,doc=2),journal(4,3,cr=10000000,doc=2),journal(5,2,500000,doc=3),journal(6,4,cr=500000,doc=3),journal(7,6,1000000,doc=3),journal(8,5,cr=1000000,doc=3),journal(9,1,200000,doc=4),journal(10,2,cr=200000,doc=4)]
stocks=[stock(1,10,30,10,doc=1),stock(2,10,30,10,doc=2),stock(3,10,30,-1,doc=3)]
common=dict(user=NS(name='Uji'),company=NS(name='Uji',theme='ocean'),can=lambda *a:True,doc_module=lambda k:'documents/'+k,plan_label='FREE',today=END,cash=cash,amoney=cash,current_role='owner',app_version='3.6.1',report_start=START,report_end=END)
contexts=[
('smart_audit','Smart Audit',dict(audit_result=smart_audit(accounts,items,warehouses,parties,docs,js,stocks,{2:21,4:21,5:20,10:20},START,END)),['PB-1','PB-2','PJ-1','Faktur mirip','-500.000,00','Neraca']),
('price_intelligence','Acis Price Intelligence',dict(price_result=price_intelligence(docs,items,[parties[1]],10,START,END),price_item_id=10,price_supplier_id=0,price_item=items[0],price_items=items,price_suppliers=[parties[1]]),['Histori faktur pembelian','Pemasok Beta','PB-1','1.000.000,00','Harga bersih terakhir']),
('cash_explanation','Ke Mana Uang Saya?',dict(bridge=cash_bridge(accounts,items,js,START,END)),['Perubahan kas aktual','Rekonsiliasi sesuai','Rp 200.000,00','Rp -500.000,00','Perubahan hutang usaha'])
]
for name,title,ctx,expected in contexts:
    html=env.get_template('app.html').render(**common,**ctx,request=NS(url=NS(path='/reports/'+name),query_params={}),analytics_name=name,title=title)
    for field in expected:assert field in html,(name,field)
    for field in ('Analisis Bisnis','workspace.js?v=361','price-intelligence.js?v=361','data-acis-price-intelligence="1"'):assert field in html,field
    if out:(out/(name+'.html')).write_text(html)
    print(name,'template passed')
# Empty states must not break template rendering.
for name,title,ctx in [
('smart_audit','Smart Audit',dict(audit_result=smart_audit([],[],[],[],[],[],[],{},START,END))),
('price_intelligence','Acis Price Intelligence',dict(price_result=price_intelligence([],[],[],0,START,END),price_item_id=0,price_supplier_id=0,price_item=None,price_items=[],price_suppliers=[])),
('cash_explanation','Ke Mana Uang Saya?',dict(bridge=cash_bridge([],[],[],START,END)))]:
    html=env.get_template('app.html').render(**common,**ctx,request=NS(url=NS(path='/reports/'+name),query_params={}),analytics_name=name,title=title)
    assert '<h1>' in html
print('Empty report templates passed')
