"""Render populated/empty dashboard and exercise action visibility without DB."""
import sys,json
from pathlib import Path
from types import SimpleNamespace as NS
from datetime import date
from decimal import Decimal
from jinja2 import Environment,FileSystemLoader,select_autoescape
from app.dashboard_ui import dashboard_metrics

out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
base=Path(__file__).resolve().parents[1]
env=Environment(loader=FileSystemLoader(base/'app/templates'),autoescape=select_autoescape(['html']))
env.filters.update(from_json=lambda v:json.loads(v or '{}'),qtyfmt=str,decimal_amount=lambda v:Decimal(str(v)))
tpl=env.get_template('app.html')
def cash(v):return 'Rp '+f'{Decimal(str(v)):,.2f}'.replace(',','_').replace('.',',').replace('_','.')
common=dict(title='Dashboard',user=NS(name='Anita'),company=NS(name='PT Acis Indonesia',theme='ocean'),request=NS(url=NS(path='/'),query_params={}),plan_label='PRO',pro_until='2027-12-20',cash=cash,today='2026-12-20',can=lambda *a:True,app_version='3.6.1',sales=123456789,profit=23456789,receivables=7654321,payables=12000000,top_expenses=[],profit_month=dict(income=200,expenses=100,profit=100),months=[dict(label=str(m),sales=m*100) for m in range(1,13)],cash_flow_days=[dict(label='12-20',incoming=200,outgoing=100)],health=[],slow_stock=[],overdue_receivables=[],overdue_payables=[],docs=[],doc_kinds={})
rows=[NS(date=f'2026-{m:02d}-01',kind='income',credit=Decimal(m*1234567),debit=0) for m in range(7,13)]
for name,items,allowed in [('dashboard',rows,True),('dashboard-empty',[],False)]:
    ui=dashboard_metrics(items,lambda r:r.kind,'2026-12',date(2026,12,20))
    ui['recent']=[dict(number='PJ-001',kind='Faktur Penjualan',date='2026-12-01',party='Pelanggan Test',amount=Decimal(1234567),url='/documents/sale?view=list#doc-1')] if allowed else []
    context=dict(common, ui=ui,can=lambda *a:allowed or a[0]=='dashboard')
    html=tpl.render(**context)
    for text in ['emerald-navy.css?v=361','global-search','mobile-back','Tren Penjualan','Saldo Kas &amp; Bank']:
        assert text in html,text
    assert ('Transaksi Baru' in html)==allowed
    assert ('PJ-001' in html)==allowed
    (out/(name+'.html')).write_text(html)
print('Rendered populated and restricted empty dashboard')
