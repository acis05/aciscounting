from pathlib import Path
from types import SimpleNamespace as NS
from datetime import datetime
from jinja2 import Environment,FileSystemLoader,select_autoescape
import json
from app.validation import format_quantity
from app.billing import PLANS,invoice_plan
from app.quotas import quota_rows
from app.permissions import subscription_info
from decimal import Decimal
root=Path(__file__).resolve().parents[1]
env=Environment(loader=FileSystemLoader(root/'app/templates'),autoescape=select_autoescape(['html']))
env.filters.update(from_json=lambda v:json.loads(v or '{}'),qtyfmt=format_quantity,decimal_amount=lambda v:Decimal(str(v)))
def cash(v):return 'Rp '+f'{Decimal(str(v)):,.2f}'.replace(',','_').replace('.',',').replace('_','.')
def money(v):return 'Rp '+f'{v:,}'.replace(',','.')
def ftime(v):return str(v or '—')
cfg=dict(bank_name='BCA',bank_number='7015-888-938',bank_holder='Aneka Cipta Informasi Solusind',notify_email='info@acisindonesia.com')
labels={'awaiting_payment':'Menunggu pembayaran','review':'Menunggu verifikasi','needs_revision':'Perlu perbaikan','approved':'Pembayaran disetujui','cancelled':'Dibatalkan'}
o=NS(id=1,number='ACIS-202612-DEMO',company_id=2,company_name='PT Contoh',pic_name='PIC Uji',whatsapp='+6281234567890',email='test@example.com',status='awaiting_payment',created_at=datetime(2026,12,19),submitted_at=None,reviewed_at=None,review_note='',amount=388000,billing_cycle='annual',verified_reference=None,activation_start=None,activation_end=None,**cfg)
proof=NS(id=2,sender_name='PIC Uji',payment_date='2026-12-19',created_at=datetime(2026,12,19),note='',extension='png',size=100)
common=dict(quota_rows=quota_rows(),title='Upgrade ke PRO',request=NS(url=NS(path='/settings/upgrade'),query_params={}),user=NS(name='PIC Uji',email='test@example.com',whatsapp='+6281234567890'),company=NS(name='PT Contoh',theme='ocean'),can=lambda *a:True,doc_module=lambda k:'documents/'+k,plan_label='FREE',today='2026-12-19',cash=cash,current_role='owner',app_version='3.7.1',pro_price_label='Rp388.000',pro_monthly_price_label='Rp49.000',billing_plans=PLANS,billing_plan=invoice_plan,billing_is_owner=True,upgrade_info=True,billing_bank=cfg,billing_money=money,billing_time=ftime,billing_token='csrf-token',billing_status_labels=labels,billing_notice='',billing_email_enabled=False,billing_activation_text='Aktivasi dalam 1×24 jam setelah bukti bayar diterima.',billing_email_status='disabled')
tpl=env.get_template('app.html')
html=tpl.render(**common,billing_order=None,billing_active=None,billing_history=[],billing_proofs=[])
assert 'Kapasitas paket FREE &amp; PRO' in html and '<strong>100</strong>' in html
assert 'name="whatsapp" type="tel" value="+6281234567890"' in html
assert 'Nama perusahaan / PT' in html and 'Nama PIC' in html and 'Nomor WhatsApp' in html and 'Buat invoice PRO' in html
plan_context=dict(common,title='Informasi Paket & Versi',request=NS(url=NS(path='/settings/plan'),query_params={}),plan_info=True,subscription=subscription_info('free',''))
plan_html=tpl.render(**plan_context)
for field in ('v3.7.1','Kapasitas paket FREE &amp; PRO','<strong>100</strong>','Faktur penjualan &amp; pembelian (per bulan)','<strong>10</strong>','10 penjualan + 10 pembelian','2.000 gabungan'):
    assert field in plan_html,field

for status in labels:
    o.status=status
    o.review_note='Uji alasan';o.activation_start='2026-12-19';o.activation_end='2027-12-18'
    prooflist=[] if status=='awaiting_payment' else [proof]
    html=tpl.render(**common,billing_order=o,billing_active=o if status in ('review','awaiting_payment','needs_revision') else None,billing_history=[o],billing_proofs=prooflist)
    for field in ('ACIS-202612-DEMO','PT Contoh','PIC Uji','+6281234567890','388.000','Unduh invoice PDF',labels[status]):assert field in html,(status,field)
    if status in ('awaiting_payment','needs_revision'):
        for field in ('7015-888-938','Aneka Cipta Informasi Solusind','name="receipt"','csrf-token','1×24'):assert field in html,(status,field)
    if status=='review':assert 'Bukti sudah diterima' in html
    if status=='approved':assert '2027-12-18' in html
admin=env.get_template('admin_billing.html')
ctx=dict(request=common['request'],counts=NS(pending=1,overdue=0,awaiting=3,approved_amount=388000,billing_cycle='annual',approved=1),csrf='csrf-token',cfg=cfg,status_labels=labels,money=money,ftime=ftime,overdue=lambda v:False,email_enabled=False,notice='',plans=PLANS,invoice_plan=invoice_plan,email_provider='disabled')
o.status='review'
html=admin.render(**ctx,orders=[o],selected_status='review',selected_cycle='all')
assert 'Menunggu verifikasi' in html and '7015-888-938' in html and 'billing-review-count' in html
html=admin.render(**ctx,order=o,billing_company=NS(name='PT Contoh',pro_until=''),proofs=[proof],latest=proof,duplicate=False,emails=[])
for field in ('Verifikasi &amp; Aktifkan PRO 1 tahun','Minta upload ulang','name="bank_reference"','name="csrf"','Unduh PNG','Email otomatis belum dikonfigurasi'):assert field in html,field
o.billing_cycle='monthly';o.amount=49000
html=tpl.render(**common,billing_order=o,billing_active=o,billing_history=[o],billing_proofs=[proof])
for field in ('PRO Bulanan','Rp 49.000','1 bulan / perusahaan','Rp 200.000'):assert field in html,field
html=admin.render(**ctx,orders=[o],selected_status='review',selected_cycle='monthly')
for field in ('PRO Bulanan','Rp 49.000','Kirim email tes','value="monthly" selected'):assert field in html,field
html=admin.render(**(ctx|dict(email_enabled=True,email_provider='resend')),order=o,billing_company=NS(name='PT Contoh',pro_until=''),proofs=[proof],latest=proof,duplicate=False,emails=[])
assert 'Verifikasi &amp; Aktifkan PRO 1 bulan' in html and 'Resend HTTPS' in html
print('Billing customer and administrator templates rendered for all statuses.')
