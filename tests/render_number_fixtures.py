"""Render actual app template without a database for browser-format smoke tests."""
from pathlib import Path
from types import SimpleNamespace as NS
from decimal import Decimal
import json,sys
from jinja2 import Environment, FileSystemLoader, select_autoescape
from app.validation import format_quantity

base=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
env=Environment(loader=FileSystemLoader(base/'app/templates'),autoescape=select_autoescape(['html']))
env.filters.update(from_json=lambda v:json.loads(v or '{}'),qtyfmt=format_quantity,decimal_amount=lambda v:Decimal(str(v)))
template=env.get_template('app.html')
def master(id,code,name,**extra):return NS(id=id,code=code,name=name,extra=json.dumps(extra))
def cash(v):return 'Rp '+f'{Decimal(str(v)):,.2f}'.replace(',','_').replace('.',',').replace('_','.')
lists=NS(item=[master(31,'B-01','AC Toshiba',type='goods',sale_price='1250000.50')],
         warehouse=[master(21,'GD-01','Gudang Utama'),master(22,'GD-02','Gudang 2')],
         customer=[master(11,'C-01','Pelanggan')],supplier=[master(12,'S-01','Pemasok')],
         coa=[master(i,c,c,type=t) for i,c,t in [(41,'1000','cash'),(42,'1010','bank'),(43,'1100','receivable'),(44,'2000','payable'),(45,'4000','income'),(46,'6000','expense'),(47,'1200','asset'),(48,'1201','expense')]],salesman=[],asset=[])
line=dict(item_id=31,warehouse_id=21,qty='9.0000',price='1250000.50',discount='1250.00',tax_rate='0.00')
common=dict(title='Transaksi',user=NS(name='Uji'),company=NS(name='Uji',theme='ocean',cutoff_date='2026-01-01'),
 can=lambda *a:True,doc_module=lambda k:'documents/'+k,plan_label='PRO',today='2026-12-19',cash=cash,current_role='owner',
 app_version='2.8.0',list_only=False,transaction_saved='',imported_count='',lists=lists,
 invoice_choices=[dict(id=9,party_id=11,number='PJ-9',remaining=Decimal('1250000.50'),control='1100'),dict(id=10,party_id=12,number='PB-10',remaining=Decimal('2500000.25'),control='2000')],
 invoice_sources=[NS(id=9,number='PJ-9',date='2026-12-18'),NS(id=10,number='PB-10',date='2026-12-18')])
for kind in ['sale','purchase','sale_return','purchase_return','journal','cash_in','cash_out','bank_in','bank_out','sale_receipt','purchase_payment','transfer','adjust']:
    party=12 if kind.startswith('purchase') else 11
    control='2000' if kind.startswith('purchase') else '1100'
    if kind in ('sale','purchase','sale_return','purchase_return'):
        payload=dict(items=[line],amount='11248754.50',control_account=control,invoice_discount='0.00',source_id=9 if kind.startswith('sale') else 10)
    elif kind=='journal':payload=dict(entries=[dict(account='6000',debit='1500000.50',credit='0',party_id=0),dict(account='1000',debit='0',credit='1500000.50',party_id=0)])
    elif kind in ('transfer','adjust'):payload=dict(qty='9.0000',amount='1500000.50',item_id=31,to_warehouse=22,adjustment_account='1201')
    elif kind in ('sale_receipt','purchase_payment'):payload=dict(amount='250000.25',bank='1010',invoice_id=9 if kind=='sale_receipt' else 10,control_account=control)
    else:payload=dict(amount='1500000.50',cash_bank_account='1000',counter_lines=[dict(account='4000' if kind.endswith('in') else '6000',amount='1500000.50')])
    doc=NS(id=111,number='111',date='2026-12-19',status='posted',kind=kind,party_id=party,warehouse_id=21,memo='')
    html=template.render(**common,request=NS(url=NS(path='/documents/'+kind),query_params={}),kind=kind,kind_label=kind,items=[doc],doc_details={111:payload})
    (out/(kind+'.html')).write_text(html)
# A minimal rendered master detail uses the same numeric formatting code.
master_ctx={k:v for k,v in common.items() if k not in ('lists',)}
html=template.render(**master_ctx,request=NS(url=NS(path='/masters/item/31'),query_params={}),kind='item',kind_label='Barang',detail_master=lists.item[0],accounts=lists.coa,opening_warehouses=lists.warehouse,units=[],opening_values=dict(qty='9.0000',amount='11250004.50',unit_cost='1250000.50',warehouse_id=21))
(out/'master.html').write_text(html)
print('Rendered',len(list(out.glob('*.html'))),'templates')
