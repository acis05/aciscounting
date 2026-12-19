"""Render the real grouped AP/AR template and check its visible structure."""
from pathlib import Path
from types import SimpleNamespace as NS
from decimal import Decimal
from jinja2 import Environment,FileSystemLoader,select_autoescape
import json
from app.validation import format_quantity
from app.party_ledger import party_ledger
root=Path(__file__).resolve().parents[1]
env=Environment(loader=FileSystemLoader(root/'app/templates'),autoescape=select_autoescape(['html']))
env.filters.update(from_json=lambda v:json.loads(v or '{}'),qtyfmt=format_quantity,decimal_amount=lambda v:Decimal(str(v)))
def cash(v):return 'Rp '+f'{Decimal(str(v)):,.2f}'.replace(',','_').replace('.',',').replace('_','.')
for name,typ,party_label in [('payables','payable','Pemasok'),('receivables','receivable','Pelanggan')]:
    accounts=[NS(id=1,code='2000' if typ=='payable' else '1100',name='Hutang' if typ=='payable' else 'Piutang')]
    parties=[NS(id=10,code='A',name=party_label+' Alfa'),NS(id=11,code='B',name=party_label+' Beta')]
    docs=[NS(id=20,kind='purchase' if typ=='payable' else 'sale',number='INV-01',party_id=10)]
    dr,cr=('0','1450000') if typ=='payable' else ('1450000','0')
    js=[NS(id=21,account_id=1,doc_id=20,date='2026-01-05',memo='Faktur',debit=dr,credit=cr),
        NS(id=22,account_id=1,doc_id=0,date='2026-01-06',memo='Jurnal',debit=dr,credit=cr)]
    groups,totals=party_ledger(typ,accounts,parties,js,docs,{},'2026-01-01','2026-12-19')
    html=env.get_template('app.html').render(title='Buku '+('Hutang' if typ=='payable' else 'Piutang'),user=NS(name='Uji'),company=NS(name='Uji',theme='ocean'),can=lambda *a:True,doc_module=lambda k:'documents/'+k,plan_label='PRO',today='2026-12-19',cash=cash,current_role='owner',app_version='2.9.0',request=NS(url=NS(path='/reports/'+name),query_params={}),report_name=name,party_groups=groups,party_totals=totals,party_label=party_label,report_start='2026-01-01',report_end='2026-12-19',report_period='Periode uji',financial_notes=['Saldo awal'])
    for item in ('<details class="party-group"',party_label+' Alfa','Tanpa '+party_label.lower(),'INV-01','Rp 1.450.000,00','Rp 2.900.000,00','format=xlsx','party-filter'):
        assert item in html,item
    assert html.count('<details class="party-group"')==2
    print(name,'HTML passed')
