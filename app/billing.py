"""Manual subscription invoice and payment helpers; no payment gateway."""
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from decimal import Decimal
import hashlib, io, os, re, secrets, smtplib, ssl, calendar, base64, json
from urllib.request import Request, build_opener, HTTPRedirectHandler
from app.permissions import PRO_PRICE_IDR, PRO_MONTHLY_PRICE_IDR
from html import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

BANK_DEFAULT={'bank_name':'BCA','bank_number':'7015-888-938','bank_holder':'Aneka Cipta Informasi Solusind',
              'notify_email':'info@acisindonesia.com'}
PROOF_MAX=5*1024*1024
OPEN_STATUSES=('awaiting_payment','review','needs_revision')
STATUS_LABELS={'awaiting_payment':'Menunggu pembayaran','review':'Menunggu verifikasi',
               'needs_revision':'Perlu perbaikan','approved':'Pembayaran disetujui','cancelled':'Dibatalkan'}
ACTIVATION_TEXT='Aktivasi paket PRO maksimal 1×24 jam setelah bukti pembayaran diterima, dengan syarat pembayaran berhasil diverifikasi.'
PLANS={
    'monthly':{'name':'PRO Bulanan','period':'1 bulan','amount':PRO_MONTHLY_PRICE_IDR},
    'annual':{'name':'PRO Tahunan','period':'1 tahun','amount':PRO_PRICE_IDR},
}
def plan_info(cycle):
    if cycle not in PLANS:raise ValueError('Pilih paket PRO Bulanan atau Tahunan.')
    return PLANS[cycle]
def invoice_plan(order):
    # v3.1 invoice rows were exclusively annual; schema migration fills annual.
    return plan_info(getattr(order,'billing_cycle','annual') or 'annual')

def money(v):
    return 'Rp '+f'{Decimal(str(v)):,.0f}'.replace(',','.')

def billing_number(today):
    return 'ACIS-'+today.strftime('%Y%m')+'-'+secrets.token_hex(5).upper()

def required_text(value,label,maxlen):
    text=' '.join(str(value or '').strip().split())
    if not text or len(text)>maxlen or any(ord(c)<32 for c in text):
        raise ValueError(label+' wajib diisi (maks. '+str(maxlen)+' karakter).')
    return text

def whatsapp(value):
    raw=str(value or '').strip()
    # Store a normalized international digit string; accept +62, 62 and 08.
    if not re.fullmatch(r'\+?[0-9().\- ]{8,29}',raw):raise ValueError('Nomor WhatsApp tidak valid.')
    digits=re.sub(r'\D','',raw)
    if digits.startswith('0'):
        if raw.startswith('+') or not digits.startswith('08'):raise ValueError('Nomor WhatsApp tidak valid.')
        digits='62'+digits[1:]
    if not 8<=len(digits)<=15 or digits.startswith('0'):raise ValueError('Nomor WhatsApp tidak valid.')
    return '+'+digits

def email_address(value):
    value=str(value or '').strip().lower()
    if len(value)>200 or not re.fullmatch(r'[^\s@<>;,]+@[^\s@<>;,]+\.[^\s@<>;,]+',value):
        raise ValueError('Alamat email tidak valid.')
    return value

def bank_number(value):
    value=str(value or '').strip()
    if not re.fullmatch(r'[0-9 -]{5,35}',value):raise ValueError('Nomor rekening tidak valid.')
    if not 5<=len(re.sub(r'\D','',value))<=24:raise ValueError('Nomor rekening tidak valid.')
    return value

def reference(value):
    # normalized unique key from actual bank statement, not client-supplied receipt
    text=required_text(value,'Referensi mutasi rekening',120).upper()
    text=''.join(c for c in text if c.isalnum())
    if not 5<=len(text)<=120:raise ValueError('Referensi mutasi rekening harus 5–120 karakter alfanumerik.')
    return text

def subscription_period(plan,pro_until,today,cycle):
    """Inclusive calendar periods; active remaining days are preserved.
    If a date does not exist in the next month/year, use that month's last day.
    """
    plan_info(cycle)
    start=today
    if plan=='pro' and pro_until:
        try:
            current=date.fromisoformat(pro_until)
            if current>=today:start=current+timedelta(days=1)
        except (ValueError,OverflowError,TypeError):pass
    if cycle=='annual':year,month=start.year+1,start.month
    else:year,month=start.year+(start.month==12),1 if start.month==12 else start.month+1
    last=calendar.monthrange(year,month)[1]
    expiry=date(year,month,last) if start.day>last else date(year,month,start.day)-timedelta(days=1)
    return start,expiry

def annual_period(plan,pro_until,today):
    # Backward compatibility for v3.1 imports/tests.
    return subscription_period(plan,pro_until,today,'annual')

def validate_proof(data):
    if not data or len(data)>PROOF_MAX:raise ValueError('Bukti pembayaran maksimal 5 MB dan tidak boleh kosong.')
    # No user-provided extension, HTML/SVG, or path; files are never served inline.
    if data.startswith(b'\x89PNG\r\n\x1a\n') and b'IEND' in data[-32:]:mime,ext='image/png','png'
    elif data.startswith(b'\xff\xd8\xff') and data.rstrip().endswith(b'\xff\xd9'):mime,ext='image/jpeg','jpg'
    elif len(data)>=12 and data[:4]==b'RIFF' and data[8:12]==b'WEBP':mime,ext='image/webp','webp'
    elif data.startswith(b'%PDF-') and b'%%EOF' in data[-1024:]:mime,ext='application/pdf','pdf'
    else:raise ValueError('Bukti harus berupa foto JPG, PNG, WebP, atau PDF yang valid.')
    return mime,ext,hashlib.sha256(data).hexdigest()

def local_time(v):
    return (v+timedelta(hours=7)).strftime('%d/%m/%Y %H:%M WIB') if v else '—'

def due_review(v,now=None):
    return bool(v and (now or datetime.utcnow())>=v+timedelta(hours=24))

def email_provider():
    sender=os.getenv('BILLING_FROM_EMAIL','').strip()
    if not sender:return 'disabled'
    if os.getenv('BILLING_RESEND_API_KEY','').strip():return 'resend'
    if os.getenv('BILLING_SMTP_HOST','').strip():return 'smtp'
    return 'disabled'

def email_enabled():return email_provider()!='disabled'

def smtp_enabled():
    return bool(os.getenv('BILLING_SMTP_HOST','').strip() and os.getenv('BILLING_FROM_EMAIL','').strip())

def smtp_send(recipient,subject,body,attachment=None):
    """Optional, TLS required. Never store credentials in application database."""
    if not smtp_enabled():return 'disabled'
    try:
        sender=email_address(os.environ['BILLING_FROM_EMAIL'])
        msg=EmailMessage();msg['From']=sender;msg['To']=email_address(recipient);msg['Subject']=subject;msg.set_content(body)
        if attachment:
            filename,pdf=attachment
            msg.add_attachment(pdf,maintype='application',subtype='pdf',filename=filename)
        mode=os.getenv('BILLING_SMTP_MODE','starttls').lower()
        port=int(os.getenv('BILLING_SMTP_PORT','465' if mode=='ssl' else '587'))
        host=os.environ['BILLING_SMTP_HOST'];ctx=ssl.create_default_context()
        if mode=='ssl':client=smtplib.SMTP_SSL(host,port,timeout=10,context=ctx)
        elif mode=='starttls':client=smtplib.SMTP(host,port,timeout=10)
        else:return 'failed'
        with client as smtp:
            if mode=='starttls':smtp.ehlo();smtp.starttls(context=ctx);smtp.ehlo()
            username=os.getenv('BILLING_SMTP_USER','');password=os.getenv('BILLING_SMTP_PASSWORD','')
            if username:smtp.login(username,password)
            smtp.send_message(msg)
        return 'sent'
    except Exception:
        # Record only the status, never credentials or raw provider errors.
        return 'failed'

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):return None

def resend_send(recipient,subject,body,attachment=None,idempotency_key=None):
    """HTTPS only, fixed provider endpoint, provider acceptance is not delivery proof."""
    if email_provider()!='resend':return 'disabled'
    try:
        payload={'from':'Aciscounting <'+email_address(os.environ['BILLING_FROM_EMAIL'])+'>',
                 'to':[email_address(recipient)],'subject':subject,'text':body}
        if attachment:
            filename,data=attachment
            payload['attachments']=[{'filename':filename,'content':base64.b64encode(data).decode('ascii')}]
        headers={'Authorization':'Bearer '+os.environ['BILLING_RESEND_API_KEY'].strip(),'Content-Type':'application/json',
                 'User-Agent':'Aciscounting-billing/3.2'}
        if idempotency_key:headers['Idempotency-Key']=idempotency_key
        request=Request('https://api.resend.com/emails',data=json.dumps(payload).encode('utf-8'),headers=headers,method='POST')
        with build_opener(_NoRedirect()).open(request,timeout=12) as response:
            result=json.loads(response.read(128*1024))
            return 'sent' if 200<=response.status<300 and isinstance(result.get('id'),str) and result['id'] else 'failed'
    except Exception:
        # Do not log API keys, provider error bodies or customer details.
        return 'failed'

def send_email(recipient,subject,body,attachment=None,idempotency_key=None):
    provider=email_provider()
    if provider=='resend':return resend_send(recipient,subject,body,attachment,idempotency_key)
    if provider=='smtp':return smtp_send(recipient,subject,body,attachment)
    return 'disabled'

def invoice_pdf(order):
    out=io.BytesIO();doc=SimpleDocTemplate(out,pagesize=A4,leftMargin=46,rightMargin=46,topMargin=46,bottomMargin=46,invariant=1)
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle('Brand',fontName='Helvetica-Bold',fontSize=21,textColor=colors.HexColor('#087a50'),leading=26))
    styles.add(ParagraphStyle('Meta',fontName='Helvetica',fontSize=10,leading=15,textColor=colors.HexColor('#475c54')))
    styles.add(ParagraphStyle('Cell',fontName='Helvetica',fontSize=10,leading=14))
    styles.add(ParagraphStyle('Total',fontName='Helvetica-Bold',fontSize=14,textColor=colors.HexColor('#064f36'),leading=19))
    def p(t,style='Cell'):return Paragraph(escape(str(t or '—')),styles[style])
    status=STATUS_LABELS.get(order.status,order.status)
    story=[p('aciscounting.id','Brand'),p('Sistem Akuntansi Simpel','Meta'),Spacer(1,20),p('INVOICE PRO','Heading1'),p(status,'Meta'),Spacer(1,12)]
    details=[['Nomor invoice',order.number],['Tanggal terbit',local_time(order.created_at)],['Nama perusahaan / PT',order.company_name],['Nama PIC',order.pic_name],['No. WhatsApp',order.whatsapp],['Email',order.email]]
    table=Table([[p(k,'Meta'),p(v)] for k,v in details],colWidths=[143,360])
    table.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,0),(-1,-1),.35,colors.HexColor('#dce9e1'))]))
    story += [table,Spacer(1,22)]
    rows=[[p('Produk','Meta'),p('Periode','Meta'),p('Nominal','Meta')],[p('Aciscounting '+invoice_plan(order)['name']),p(invoice_plan(order)['period']+' / perusahaan'),p(money(order.amount))]]
    t=Table(rows,colWidths=[222,147,134]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5f2eb')),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9),('LINEBELOW',(0,-1),(-1,-1),.5,colors.HexColor('#dce9e1'))]))
    story += [t,Spacer(1,12),p('Total '+money(order.amount),'Total'),Spacer(1,20),p('Informasi Transfer','Heading2'),p('Bank: '+order.bank_name),p('No. rekening: '+order.bank_number),p('Atas nama: '+order.bank_holder),Spacer(1,14)]
    if order.status=='approved':
        story += [p('Pembayaran telah disetujui.'),p('Masa PRO yang ditambahkan: '+str(order.activation_start or '—')+' s.d. '+str(order.activation_end or '—'))]
    elif order.status=='cancelled':story += [p('Invoice dibatalkan. Jangan melakukan pembayaran ke invoice ini.')]
    else:story += [p('Upload bukti pembayaran pada Pengaturan > Upgrade ke PRO.'),p(ACTIVATION_TEXT)]
    story += [Spacer(1,18),p('Invoice langganan aplikasi, bukan faktur pajak. Hubungi '+order.notify_email+' jika memerlukan bantuan.','Meta')]
    doc.build(story);return out.getvalue()
