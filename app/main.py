import os, json, io, csv, secrets, base64, hmac
from datetime import datetime, date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from contextlib import contextmanager
from fastapi import FastAPI, Request, Depends, Form, HTTPException, UploadFile, File
from fastapi.responses import RedirectResponse, StreamingResponse, Response, HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from app.admin_sessions import ScopedSessionMiddleware, admin_path, ADMIN_LOGIN, activation_state, admin_credential_tag
from app.admin_origin import admin_request_error, origin_diagnostics
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, DateTime, Numeric, Text, Boolean, LargeBinary, UniqueConstraint, func, or_
from sqlalchemy.orm import declarative_base, sessionmaker, deferred
from sqlalchemy.exc import IntegrityError
from app.validation import COA_LABELS, iso_date, numeric, line_warehouse, format_quantity
from app.replay import ReplayNode, plan_replay
from app.permissions import APP_VERSION, PRO_PRICE_IDR, PRO_PRICE_LABEL, PRO_MONTHLY_PRICE_LABEL, ROLES, MODULES, ACTIONS, doc_module, is_allowed, role_matrix, matrix_from_form, subscription_info, business_today
from argon2 import PasswordHasher
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4, A5, letter
from reportlab.lib.utils import simpleSplit, ImageReader
from html import escape
from app.financial_reports import report_model, export_xlsx, export_pdf
from app.party_ledger import party_ledger, party_export_rows
from app.business_analytics import smart_audit, price_intelligence, cash_bridge, cents
from app import billing as bill
from app.dashboard_ui import dashboard_metrics, document_url
from app.quotas import FREE_LIMITS, MASTER_LABELS, INVOICE_KINDS as QUOTA_INVOICE_KINDS, master_limit, document_quota_error, quota_rows, PRO_USER_LIMIT
from app.inventory_detail import inventory_detail, export_detail, TITLES as DETAIL_TITLES
from app import bank_reconciliation as br
from app import easy_start as es
from app.contacts import contact_phone, wa_link, contact_matches, USER_WHATSAPP_COLUMN_SQLITE, USER_WHATSAPP_COLUMN_POSTGRES

D=Decimal
ZERO=D('0.00')
def dec(v):
    try: return numeric(v)
    except ValueError as exc: raise HTTPException(400,str(exc))
def transaction_date(value):
    try: return iso_date(value)
    except (ValueError, TypeError): raise HTTPException(400,'Tanggal tidak valid. Gunakan DD/MM/YYYY atau YYYY-MM-DD.')
def form_id(value):
    try: return int(value or 0)
    except (TypeError,ValueError): raise HTTPException(400,'Pilihan data tidak valid')
def quantity_value(value):
    try: return numeric(value,4)
    except ValueError as exc: raise HTTPException(400,str(exc))
def cash(v): return 'Rp '+f'{dec(v):,.2f}'.replace(',','_').replace('.',',').replace('_','.')
DB=os.getenv('DATABASE_URL','sqlite:///./accounting.db').replace('postgres://','postgresql://',1)
engine=create_engine(DB,pool_pre_ping=True,connect_args={'check_same_thread':False} if DB.startswith('sqlite') else {})
Session=sessionmaker(bind=engine,expire_on_commit=False)
Base=declarative_base(); ph=PasswordHasher()
class User(Base):
 __tablename__='users';id=Column(Integer,primary_key=True);email=Column(String(200),unique=True,nullable=False);name=Column(String(120));password=Column(String(300));company_id=Column(Integer,ForeignKey('companies.id'));suspended=Column(Boolean,default=False);must_change_password=Column(Boolean,default=False);whatsapp=Column(String(24),nullable=False,default='',server_default='')
class UsageEvent(Base):
 __tablename__='usage_events';id=Column(Integer,primary_key=True);user_id=Column(Integer,index=True,nullable=False);company_id=Column(Integer,index=True,nullable=False);action=Column(String(40),nullable=False);created_at=Column(DateTime,default=datetime.utcnow,index=True)
class UserExperience(Base):
 # No backfill: users from older versions deliberately have no pending welcome.
 __tablename__='user_experiences'
 user_id=Column(Integer,ForeignKey('users.id'),primary_key=True)
 mode=Column(String(12),nullable=False,default='complete')
 state=Column(String(12),nullable=False,default='done')
 new_account=Column(Boolean,nullable=False,default=False)
 created_at=Column(DateTime,default=datetime.utcnow,nullable=False)
class Company(Base):
 __tablename__='companies';id=Column(Integer,primary_key=True);name=Column(String(150),nullable=False);theme=Column(String(30),default='ocean');locked_through=Column(String(10),default='');cutoff_date=Column(String(10),default='');plan=Column(String(10),default='free');pro_until=Column(String(10),default='')
class Master(Base):
 __tablename__='masters';id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True,nullable=False);kind=Column(String(25),nullable=False);code=Column(String(60),nullable=False);name=Column(String(180),nullable=False);extra=Column(Text,default='{}');active=Column(Boolean,default=True);__table_args__=(UniqueConstraint('company_id','kind','code'),)
class Document(Base):
 __tablename__='documents';id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True,nullable=False);kind=Column(String(40),nullable=False);number=Column(String(60),nullable=False);date=Column(String(10),nullable=False);party_id=Column(Integer);warehouse_id=Column(Integer);status=Column(String(15),default='draft');memo=Column(Text,default='');payload=Column(Text,default='{}');created_at=Column(DateTime,default=datetime.utcnow);__table_args__=(UniqueConstraint('company_id','number'),)
class Journal(Base):
 __tablename__='journals';id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True);doc_id=Column(Integer,ForeignKey('documents.id'),index=True);date=Column(String(10));account_id=Column(Integer);debit=Column(Numeric(18,2),default=0);credit=Column(Numeric(18,2),default=0);memo=Column(Text,default='')
class Stock(Base):
 __tablename__='stocks';id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True);doc_id=Column(Integer,ForeignKey('documents.id'),index=True);date=Column(String(10));item_id=Column(Integer);warehouse_id=Column(Integer);qty=Column(Numeric(18,4),default=0);value=Column(Numeric(18,2),default=0);unit_cost=Column(Numeric(18,4),default=0)
class JournalParty(Base):
 __tablename__='journal_parties';id=Column(Integer,primary_key=True);journal_id=Column(Integer,ForeignKey('journals.id'),unique=True);company_id=Column(Integer,index=True);party_id=Column(Integer,index=True)
class Activity(Base):
 __tablename__='activities';id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True);user_id=Column(Integer);action=Column(String(40));entity=Column(String(40));entity_id=Column(Integer);detail=Column(Text);created_at=Column(DateTime,default=datetime.utcnow)
class MemberRole(Base):
 __tablename__='member_roles';id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True);user_id=Column(Integer,unique=True);role=Column(String(30),default='viewer')
class RoleRule(Base):
 __tablename__='role_rules';id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True);role=Column(String(30));module=Column(String(40));action=Column(String(20));allowed=Column(Boolean,default=False);__table_args__=(UniqueConstraint('company_id','role','module','action'),)
class PrintTemplate(Base):
 __tablename__='print_templates';id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True);kind=Column(String(20));paper=Column(String(15),default='A4');title=Column(String(100));footer=Column(String(300));logo=Column(Text,default='');settings=Column(Text,default='{}');__table_args__=(UniqueConstraint('company_id','kind'),)
# Platform subscriptions are separate from each customer's accounting ledger.
class BillingSettings(Base):
 __tablename__='billing_settings';id=Column(Integer,primary_key=True);bank_name=Column(String(60),nullable=False);bank_number=Column(String(40),nullable=False);bank_holder=Column(String(180),nullable=False);notify_email=Column(String(200),nullable=False)
class BillingInvoice(Base):
 __tablename__='billing_invoices';id=Column(Integer,primary_key=True);company_id=Column(Integer,ForeignKey('companies.id'),index=True,nullable=False);user_id=Column(Integer,ForeignKey('users.id'),nullable=False);number=Column(String(60),unique=True,nullable=False);company_name=Column(String(180),nullable=False);pic_name=Column(String(120),nullable=False);whatsapp=Column(String(24),nullable=False);email=Column(String(200),nullable=False);bank_name=Column(String(60),nullable=False);bank_number=Column(String(40),nullable=False);bank_holder=Column(String(180),nullable=False);notify_email=Column(String(200),nullable=False);amount=Column(Integer,nullable=False);billing_cycle=Column(String(10),nullable=False,default='annual',server_default='annual');status=Column(String(30),index=True,nullable=False,default='awaiting_payment');created_at=Column(DateTime,default=datetime.utcnow,nullable=False);submitted_at=Column(DateTime);reviewed_at=Column(DateTime);review_note=Column(String(500),default='');verified_reference=Column(String(120),unique=True);verified_proof_hash=Column(String(64),unique=True);activation_start=Column(String(10));activation_end=Column(String(10))
class BillingProof(Base):
 __tablename__='billing_proofs';id=Column(Integer,primary_key=True);invoice_id=Column(Integer,ForeignKey('billing_invoices.id'),index=True,nullable=False);sender_name=Column(String(120),nullable=False);payment_date=Column(String(10),nullable=False);note=Column(String(240),default='');mime=Column(String(40),nullable=False);extension=Column(String(5),nullable=False);sha256=Column(String(64),index=True,nullable=False);size=Column(Integer,nullable=False);data=deferred(Column(LargeBinary,nullable=False));created_at=Column(DateTime,default=datetime.utcnow,nullable=False)
class BillingEmail(Base):
 __tablename__='billing_emails';id=Column(Integer,primary_key=True);invoice_id=Column(Integer,ForeignKey('billing_invoices.id'),index=True,nullable=False);kind=Column(String(30),nullable=False);recipient=Column(String(200),nullable=False);subject=Column(String(240),nullable=False);body=Column(Text,nullable=False);status=Column(String(20),default='queued',nullable=False);created_at=Column(DateTime,default=datetime.utcnow,nullable=False);sent_at=Column(DateTime)
# Reconciliation is independent of the accounting ledger, additive schema.
class BankStatementBatch(Base):
 __tablename__='bank_statement_batches'
 id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True,nullable=False);account_id=Column(Integer,nullable=False);digest=Column(String(64),nullable=False);created_at=Column(DateTime,default=datetime.utcnow)
 __table_args__=(UniqueConstraint('company_id','account_id','digest'),)
class BankStatementRow(Base):
 __tablename__='bank_statement_rows'
 id=Column(Integer,primary_key=True);company_id=Column(Integer,index=True,nullable=False);account_id=Column(Integer,nullable=False);batch_id=Column(Integer,ForeignKey('bank_statement_batches.id'),index=True,nullable=False)
 date=Column(String(10),nullable=False);description=Column(String(300),default='');reference=Column(String(120),default='');amount=Column(Numeric(18,2),nullable=False)
 match_doc_id=Column(Integer);match_signature=Column(String(64));__table_args__=(UniqueConstraint('company_id','account_id','match_doc_id'),)
Base.metadata.create_all(engine)
# Additive schema migration for PostgreSQL and SQLite; no existing columns removed.
from sqlalchemy import inspect, text as sqltext
with engine.begin() as connection:
 if 'companies' in inspect(connection).get_table_names() and 'cutoff_date' not in {c['name'] for c in inspect(connection).get_columns('companies')}:
  connection.execute(sqltext("ALTER TABLE companies ADD COLUMN cutoff_date VARCHAR(10) DEFAULT ''"))
 for table,col,sql in [('users','suspended','BOOLEAN DEFAULT FALSE'),('users','must_change_password','BOOLEAN DEFAULT FALSE'),('companies','plan',"VARCHAR(10) DEFAULT 'free'"),('companies','pro_until',"VARCHAR(10) DEFAULT ''")]:
  if table in inspect(connection).get_table_names() and col not in {c['name'] for c in inspect(connection).get_columns(table)}:
   connection.execute(sqltext(f'ALTER TABLE {table} ADD COLUMN {col} {sql}'))
 # Old accounts remain usable and have no WhatsApp until a contact is entered.
 if 'whatsapp' not in {c['name'] for c in inspect(connection).get_columns('users')}:
  if connection.dialect.name=='postgresql':
   connection.execute(sqltext(USER_WHATSAPP_COLUMN_POSTGRES))
  else:
   connection.execute(sqltext(USER_WHATSAPP_COLUMN_SQLITE))
 # All v3.1 invoices were paid/issued for 1 year. Keep their exact amounts and
 # statuses; the additive default backfills the billing cycle without rewriting entitlement.
 if 'billing_cycle' not in {c['name'] for c in inspect(connection).get_columns('billing_invoices')}:
  if connection.dialect.name=='postgresql':
   connection.execute(sqltext("ALTER TABLE billing_invoices ADD COLUMN IF NOT EXISTS billing_cycle VARCHAR(10) NOT NULL DEFAULT 'annual'"))
  else:
   connection.execute(sqltext("ALTER TABLE billing_invoices ADD COLUMN billing_cycle VARCHAR(10) NOT NULL DEFAULT 'annual'"))
 if 'print_templates' in inspect(connection).get_table_names() and 'settings' not in {c['name'] for c in inspect(connection).get_columns('print_templates')}:
  connection.execute(sqltext("ALTER TABLE print_templates ADD COLUMN settings TEXT DEFAULT '{}'"))
app=FastAPI(title='aciscounting.id',version=APP_VERSION)
SESSION_SECRET=os.getenv('SECRET_KEY','DEV_ONLY_CHANGE_THIS_SECRET')
app.add_middleware(ScopedSessionMiddleware,secret_key=SESSION_SECRET,https_only=os.getenv('COOKIE_SECURE','false').lower()=='true')
ROOT=os.path.dirname(__file__);tplfilter=lambda v: json.loads(v or '{}');app.mount('/static',StaticFiles(directory=ROOT+'/static'),name='static');tpl=Jinja2Templates(directory=ROOT+'/templates');tpl.env.filters['from_json']=tplfilter;tpl.env.filters['qtyfmt']=format_quantity;tpl.env.filters['decimal_amount']=dec
@app.exception_handler(HTTPException)
async def friendly_error(req:Request,exc:HTTPException):
 track_error(req,exc.status_code,exc.detail)
 if req.url.path.startswith('/health') or 'application/json' in req.headers.get('accept',''):
  return Response(content=json.dumps({'detail':str(exc.detail)}),status_code=exc.status_code,media_type='application/json')
 if admin_path(req.url.path):
  # A stale GET may safely resume at the dedicated login. Never replay an
  # activation POST after login; it must be freshly confirmed.
  session_missing=exc.status_code==403 and str(exc.detail)=='Login administrator diperlukan'
  if session_missing and req.method=='GET':
   return go(ADMIN_LOGIN+'?expired=1')
  is_login=req.url.path==ADMIN_LOGIN
  target=ADMIN_LOGIN if is_login or session_missing or exc.status_code==401 else '/platform-admin'
  heading='Login administrator diperlukan' if session_missing else 'Permintaan admin belum dapat diproses'
  suggestion='Silakan login admin kembali, buka data perusahaan, lalu periksa status sebelum mengulangi aktivasi.' if session_missing else 'Periksa pesan di bawah. Jika akan mengulangi aktivasi, pastikan masa berlaku PRO belum berubah.'
  if is_login:suggestion='Gunakan akun ADMIN_EMAIL dan password admin yang dikonfigurasi di Railway, bukan akun pengguna akuntansi.'
  if str(exc.detail).startswith('Origin permintaan tidak valid'):suggestion='Permintaan berasal dari alamat web yang tidak diizinkan. Buka alamat panel resmi langsung di browser; mengganti password tidak mengatasi error Origin.'
  if str(exc.detail).startswith('Form tidak valid'):suggestion='Buka ulang halaman login atau panel admin, pastikan cookie diizinkan, dan kirim ulang form terbaru. Password tidak perlu diganti untuk error ini.'
  return tpl.TemplateResponse('admin_error.html',{'request':req,'app_version':APP_VERSION,'heading':heading,'message':str(exc.detail),'suggestion':suggestion,'target':target,'button':'Login Admin' if target==ADMIN_LOGIN else 'Kembali ke Panel Admin'},status_code=exc.status_code)
 message=escape(str(exc.detail))
 is_quota=exc.status_code==403 and str(exc.detail).startswith(('Batas FREE','Kuota FREE','Batas PRO'))
 heading='Batas paket tercapai' if is_quota else 'Transaksi belum dapat diproses'
 suggestion='Data yang sudah tersimpan tetap tersedia. Periksa kapasitas paket di Pengaturan.' if is_quota else 'Periksa data atau pengaturan COA, lalu coba kembali.'
 back=escape(req.headers.get('referer','/'),quote=True)
 login_hint=''
 if req.url.path=='/login' and exc.status_code==401:
  heading='Login pengguna belum berhasil'
  suggestion='Periksa email dan password akun pengguna. Untuk akun administrator platform, gunakan halaman Login Admin yang terpisah.'
  back='/login'
  login_hint='<p><a href="/platform-admin/login">Login Admin Platform</a></p>'
 return HTMLResponse(f'''<!doctype html><html lang="id"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Informasi Transaksi</title><style>body{{font-family:system-ui;background:#f2f8f4;color:#18392d;padding:30px}}.box{{background:white;border-radius:16px;padding:28px;max-width:540px;margin:9vh auto;box-shadow:0 12px 35px #1232}}a{{display:inline-block;padding:12px 18px;background:#0c8052;color:white;border-radius:9px;text-decoration:none}}</style><div class="box"><h2>{heading}</h2><p>{message}</p><p>{suggestion}</p><a href="{back}">Kembali ke aplikasi</a>{login_hint}</div></html>''',status_code=exc.status_code)

@app.exception_handler(IntegrityError)
async def integrity_error(req:Request,exc:IntegrityError):
 # The database remains the final guard against simultaneous duplicate writes.
 detail=str(exc.orig).lower()
 if 'unique' in detail and ('documents' in detail or 'document' in detail):
  msg='Nomor dokumen sudah digunakan. Gunakan nomor lain.'
 elif 'unique' in detail:
  msg='Data dengan kode atau nomor tersebut sudah tersedia.'
 else:
  msg='Data tidak dapat disimpan karena masih terkait dengan data lain atau tidak memenuhi aturan database.'
 return await friendly_error(req,HTTPException(409,msg))

@app.middleware('http')
async def billing_upload_limit(req:Request,call_next):
 if req.method=='POST' and req.url.path.startswith('/settings/upgrade/') and req.url.path.endswith('/upload'):
  try:length=int(req.headers.get('content-length','0'))
  except ValueError:length=0
  if length>bill.PROOF_MAX+128*1024:
   return await friendly_error(req,HTTPException(413,'Bukti pembayaran maksimal 5 MB.'))
 try:
  response=await call_next(req)
 except Exception:
  track_error(req,500,'');raise
 if response.status_code==422 or response.status_code>=500:track_error(req,response.status_code,'')
 return response

@app.get('/health')
def health():return {'status':'ok'}
def db():
 with Session() as s:
  try:yield s
  except Exception:
   s.rollback()
   raise
def user(req,s):
 uid=req.session.get('uid');u=s.get(User,uid) if uid else None
 if not u:raise HTTPException(401,'Silakan login terlebih dahulu')
 if u.suspended:raise HTTPException(403,'Akun dinonaktifkan. Hubungi administrator aciscounting.id')
 if u.must_change_password and req.url.path not in ('/account/password','/logout'):
  raise HTTPException(403,'Password sementara harus diganti terlebih dahulu di /account/password')
 return u
def is_pro(s,cid):
 c=s.get(Company,cid)
 return bool(c and subscription_info(c.plan,c.pro_until)['plan']=='PRO')
def lock_company_ledger(s,cid):
 """Serialize stock/ledger mutations per tenant; transaction lock ends at commit/rollback.
 PostgreSQL row locking, SQLite obtains a write reservation with a no-op update.
 """
 if engine.dialect.name=='sqlite':
  s.execute(sqltext('UPDATE companies SET plan=plan WHERE id=:cid'),{'cid':cid})
 company=s.query(Company).filter_by(id=cid).populate_existing().with_for_update().one_or_none()
 if not company:raise HTTPException(404,'Perusahaan tidak ditemukan')
 return company

def enforce_master_limit(s,cid,kind,additional=1):
 plan='PRO' if is_pro(s,cid) else 'FREE'
 limit=master_limit(plan,kind)
 if limit is None:return
 current=s.query(func.count(Master.id)).filter_by(company_id=cid,kind=kind).scalar() or 0
 if current+additional>limit:
  if plan=='PRO':raise HTTPException(403,f'Batas PRO {limit} barang/jasa' if kind=='item' else f'Batas PRO {limit} gudang')
  label=MASTER_LABELS.get(kind,kind)
  suffix=' Upgrade PRO untuk menambah.' if plan=='FREE' else ''
  raise HTTPException(403,f'Batas {plan} {label}: {limit} data.{suffix}')
def enforce_document_limit(s,cid,kind,date_value,exclude_id=None):
 # Caller holds the per-company ledger lock, so concurrent requests cannot
 # both consume the last quota slot. Count document rows, including legacy
 # drafts, exactly once; exclude opening balances from operational quota.
 plan='PRO' if is_pro(s,cid) else 'FREE'
 if plan=='PRO' and kind not in QUOTA_INVOICE_KINDS:return
 if kind=='opening':return
 month=date_value[:7]
 q=s.query(Document.kind,func.count(Document.id)).filter(
  Document.company_id==cid,Document.date>=month+'-01',Document.date<=month+'-31')
 if plan=='PRO':q=q.filter(Document.kind.in_(QUOTA_INVOICE_KINDS))
 else:q=q.filter(Document.kind!='opening')
 if exclude_id is not None:q=q.filter(Document.id!=exclude_id)
 counts=dict(q.group_by(Document.kind).all())
 error=document_quota_error(plan,kind,counts)
 if error:raise HTTPException(403,error)

def configured_admin():
 return (os.getenv('ADMIN_EMAIL','').strip().lower(),os.getenv('ADMIN_PASSWORD',''),os.getenv('ADMIN_PASSWORD_HASH',''))

def admin_session_valid(req):
 email,password,password_hash=configured_admin()
 expected=admin_credential_tag(SESSION_SECRET,email,password,password_hash)
 current=req.session.get('admin_credential_tag','')
 return bool(req.session.get('platform_admin') and expected and isinstance(current,str) and hmac.compare_digest(current.encode('utf-8'),expected.encode('ascii')))

def admin_required(req):
 if not admin_session_valid(req):
  if req.session.get('platform_admin'):req.session.clear()
  raise HTTPException(403,'Login administrator diperlukan')

def admin_post_origin(req,csrf=''):
 # Railway terminates HTTPS at the proxy. The browser's opaque/missing
 # Origin is acceptable only with the signed-session form token and no
 # contradictory cross-site metadata. Require CSRF on every admin POST.
 base=f'{req.url.scheme}://{req.url.netloc}'
 error=admin_request_error(req.headers,os.environ,base,req.session.get('billing_csrf',''),csrf)
 if error=='origin':
  raise HTTPException(403,'Origin permintaan tidak valid. Buka panel dari https://app.aciscounting.id/platform-admin/login, atau konfigurasikan domain HTTPS resmi pada ADMIN_ALLOWED_ORIGINS. '+origin_diagnostics(req.headers))
 if error=='csrf':
  raise HTTPException(403,'Form tidak valid atau sesi berubah. Muat ulang halaman.')

def owned(s,cls,id,cid):
 x=s.get(cls,id)
 if not x or x.company_id!=cid:raise HTTPException(404,'Data tidak ditemukan')
 return x
def role_of(s,u):
 r=s.query(MemberRole).filter_by(user_id=u.id,company_id=u.company_id).first()
 return r.role if r else 'owner'
def role_permissions(s,u):
 role=role_of(s,u)
 stored={(r.module,r.action):r.allowed for r in s.query(RoleRule).filter_by(company_id=u.company_id,role=role).all()} if role!='owner' else {}
 return role,stored
def authorize(s,u,action,module):
 role,stored=role_permissions(s,u)
 if not is_allowed(role,stored,module,action):
  label=MODULES.get(module,('',module,()))[1]
  raise HTTPException(403,f'Hak akses {ACTIONS.get(action,action)} pada {label} tidak diizinkan')
def owner_required(s,u):
 if role_of(s,u)!='owner':raise HTTPException(403,'Hanya Owner yang dapat mengelola pengguna dan hak akses')
def audit(s,u,action,entity,entity_id,detail=''):
 s.add(Activity(company_id=u.company_id,user_id=u.id,action=action,entity=entity,entity_id=entity_id,detail=str(detail)[:3000]))
def usage(s,u,action):
 s.add(UsageEvent(user_id=u.id,company_id=u.company_id,action=action))
EXPERIENCE_MODULES,EXPERIENCE_LABELS=es.module_map(MODULES)
def experience_mode(s,u):
 x=s.get(UserExperience,u.id)
 return x.mode if x and x.mode in ('simple','complete') else 'complete'
def welcome_pending(s,u):
 x=s.get(UserExperience,u.id)
 if not x or x.state!='pending':return False
 c=s.get(Company,u.company_id)
 # Paid/previously paid companies and any established company continue untouched.
 if role_of(s,u)!='owner' or not c or c.plan!='free' or c.pro_until or c.cutoff_date or s.query(Document.id).filter(Document.company_id==c.id,Document.kind!='opening').first():
  x.state='done';s.commit();return False
 return True
def experience_event(s,u,action,window=60):
 if len(action)>40:return
 if window and s.query(UsageEvent.id).filter_by(user_id=u.id,action=action).filter(UsageEvent.created_at>=datetime.utcnow()-timedelta(seconds=window)).first():return
 usage(s,u,action)
def page_module(path):
 normalized=path.strip('/') or 'dashboard'
 if normalized.startswith(('masters/','documents/')):normalized='/'.join(normalized.split('/')[:2])
 if normalized.startswith('documents/'):normalized=doc_module(normalized.split('/')[1])
 return EXPERIENCE_MODULES.get(normalized,'')
def track_error(req,status,detail):
 # Best effort, independent of rolled-back ledger changes. No transaction data.
 if req.method!='POST' or not (req.url.path.startswith('/documents/') or req.url.path=='/easy-start/transaction'):return
 code=page_module('/'.join(req.url.path.split('/')[:3]))
 if not code:return
 try:
  with Session() as session:
   u=user(req,session);experience_event(session,u,'error:'+code+':'+es.classify_error(status,detail));session.commit()
 except Exception:pass
def go(path):return RedirectResponse(path,status_code=303)
def page(req,s,title,**ctx):
 try:u=user(req,s)
 except HTTPException:u=None
 c=s.get(Company,u.company_id) if u else None
 role,stored=role_permissions(s,u) if u else ('',{})
 can=lambda module,action='view':is_allowed(role,stored,module,action) if u else False
 sub=subscription_info(c.plan,c.pro_until) if c else subscription_info('free','')
 if u and req.url.path.startswith('/reports/'):
  usage(s,u,'report');s.commit()
 return tpl.TemplateResponse('app.html',{'request':req,'title':title,'user':u,'company':c,'cash':cash,'coa_labels':COA_LABELS,
  'today':business_today().isoformat(),'plan_label':sub['plan'],'pro_until':(c.pro_until if c else ''),'subscription':sub,
  'experience_mode':experience_mode(s,u) if u else 'complete','simple_paths':es.SIMPLE_PATHS,'experience_csrf':billing_token(req) if u else '', 'experience_module':page_module(req.url.path),'app_version':APP_VERSION,'quota_rows':quota_rows(),'pro_price_label':PRO_PRICE_LABEL,'pro_monthly_price_label':PRO_MONTHLY_PRICE_LABEL,'can':can,'current_role':role,'doc_module':doc_module,**ctx})
ACCOUNTS=[('1000','Kas','cash'),('1010','Bank','bank'),('1100','Piutang Usaha','receivable'),('1200','Persediaan','asset'),('1500','Aset Tetap','asset'),('1590','Akumulasi Penyusutan','contra_asset'),('2000','Hutang Usaha','payable'),('3000','Modal','equity'),('3090','Opening Balance Equity','equity'),('3100','Laba Ditahan','equity'),('4000','Penjualan','income'),('4010','Retur Penjualan','contra_income'),('5000','HPP','cogs'),('6000','Beban Operasional','expense'),('6100','Beban Penyusutan','expense'),('1201','Selisih Persediaan','expense'),('1150','PPN Masukan','asset'),('2100','PPN Keluaran','liability')]
def seed(s,cid):
 for code,name,typ in ACCOUNTS:s.add(Master(company_id=cid,kind='coa',code=code,name=name,extra=json.dumps({'type':typ,'system_code':code})))
 s.add(Master(company_id=cid,kind='warehouse',code='GD-01',name='Gudang Utama'))
def master(s,cid,kind,mid):
 x=owned(s,Master,mid,cid)
 if x.kind!=kind:raise HTTPException(400,'Jenis master tidak sesuai')
 return x
SYSTEM_CODES={c:(n,t) for c,n,t in ACCOUNTS}
def system_code(x):
 e=json.loads(x.extra or '{}')
 return e.get('system_code') or x.code

def ensure_system_coas(s,cid):
 # Safe idempotent migration for older companies; do not replace renamed system accounts.
 existing=s.query(Master).filter_by(company_id=cid,kind='coa').all()
 for x in existing:
  code=system_code(x)
  if code in ('1000','1010','1100','2000','5000','3100'):
   data=json.loads(x.extra or '{}');data['type']=SYSTEM_CODES[code][1];data['system_code']=code;x.extra=json.dumps(data)
 aliases={system_code(x) for x in existing}
 for code,(name,typ) in SYSTEM_CODES.items():
  if code not in aliases:
   if any(x.code==code for x in existing):
    raise HTTPException(400,f'Kode akun {code} sudah dipakai akun lain; periksa COA')
   x=Master(company_id=cid,kind='coa',code=code,name=name,extra=json.dumps({'type':typ,'system_code':code}))
   s.add(x);existing.append(x)
 s.flush()

def coa(s,cid,code):
 ensure_system_coas(s,cid)
 for x in s.query(Master).filter_by(company_id=cid,kind='coa').all():
  if x.code==code or system_code(x)==code:return x.id
 raise HTTPException(400,f'Akun {code} belum tersedia')
def account_type(x):
 return json.loads(x.extra or '{}').get('type','asset')
def account_for(s,cid,code,allowed=None):
 aid=coa(s,cid,code);x=s.get(Master,aid)
 if allowed and account_type(x) not in allowed:raise HTTPException(400,'Tipe akun tidak sesuai: '+x.name)
 return x
def item_accounts(s,cid,item):
 e=json.loads(item.extra or '{}');kind=e.get('type','goods')
 fields=('inventory_account','cogs_account','income_account') if kind=='goods' else ('expense_account','cogs_account','income_account')
 defaults={'inventory_account':'1200','cogs_account':'5000','income_account':'4000','expense_account':'6000'}
 return kind,{f:account_for(s,cid,e.get(f) or defaults[f]).code for f in fields}
def lines(s,doc,entries):
 debit=sum((dec(x[1]) for x in entries),ZERO);credit=sum((dec(x[2]) for x in entries),ZERO)
 if debit!=credit:raise HTTPException(400,f'Jurnal tidak seimbang: {debit} / {credit}')
 journal_entries=json.loads(doc.payload or '{}').get('entries',[]) if doc.kind=='journal' else []
 for idx,(code,dr,cr) in enumerate(entries):
  if dec(dr)<0 or dec(cr)<0:raise HTTPException(400,'Jurnal negatif tidak diperbolehkan')
  if dec(dr) or dec(cr):
   j=Journal(company_id=doc.company_id,doc_id=doc.id,date=doc.date,account_id=coa(s,doc.company_id,code),debit=dec(dr),credit=dec(cr),memo=doc.memo);s.add(j);s.flush()
   typ=account_type(s.get(Master,j.account_id))
   if typ in ('receivable','payable'):
    party=doc.party_id
    if doc.kind=='journal':
     party=int(journal_entries[idx].get('party_id') or 0)
    if party:s.add(JournalParty(journal_id=j.id,company_id=doc.company_id,party_id=party))
def balances(s,cid,item,warehouse=None,at_doc=None):
 q=s.query(Stock).filter_by(company_id=cid,item_id=item)
 if warehouse:q=q.filter_by(warehouse_id=warehouse)
 if at_doc:
  # Opening balances are first on their own date; normal movements use stable document ID order.
  opening_ids=s.query(Document.id).filter_by(company_id=cid,kind='opening')
  q=q.filter(or_(Stock.date<at_doc.date, (Stock.date==at_doc.date)&or_(Stock.doc_id<=at_doc.id,Stock.doc_id.in_(opening_ids))))
 rows=q.order_by(Stock.date,Stock.id).all()
 return sum((D(x.qty) for x in rows),D(0)),sum((D(x.value) for x in rows),D(0))
def move(s,doc,item,warehouse,qty,value):
 master(s,doc.company_id,'item',item);master(s,doc.company_id,'warehouse',warehouse)
 s.add(Stock(company_id=doc.company_id,doc_id=doc.id,date=doc.date,item_id=item,warehouse_id=warehouse,qty=qty,value=dec(value),unit_cost=(dec(value)/D(qty) if qty else 0)))
def stockout(s,doc,item,warehouse,qty):
 if qty<=0:raise HTTPException(400,'Jumlah harus positif')
 whq,_=balances(s,doc.company_id,item,warehouse,at_doc=doc)
 if whq<qty:raise HTTPException(400,'Stok gudang tidak cukup')
 totalq,totalv=balances(s,doc.company_id,item,at_doc=doc)
 cost=(totalv/totalq) if totalq>0 else D(0)
 value=dec(totalv if qty==totalq else cost*qty);move(s,doc,item,warehouse,-qty,-value);return value

def invoice_outstanding(s,cid,invoice):
 """Outstanding for an invoice using explicit invoice-linked posted receipts/payments."""
 if invoice.company_id!=cid or invoice.kind not in ('sale','purchase') or invoice.status!='posted':return ZERO
 p=json.loads(invoice.payload or '{}')
 if p.get('pay_cash'):return ZERO
 total=dec(p.get('amount',0))
 settle_kind='sale_receipt' if invoice.kind=='sale' else 'purchase_payment'
 settlements=s.query(Document).filter_by(company_id=cid,kind=settle_kind,status='posted',party_id=invoice.party_id).all()
 used=sum((dec(json.loads(d.payload or '{}').get('amount',0)) for d in settlements if int(json.loads(d.payload or '{}').get('invoice_id') or 0)==invoice.id),ZERO)
 return_kind='sale_return' if invoice.kind=='sale' else 'purchase_return'
 returns=s.query(Document).filter_by(company_id=cid,kind=return_kind,status='posted').all()
 credited=sum((dec(json.loads(d.payload or '{}').get('amount',0)) for d in returns if int(json.loads(d.payload or '{}').get('source_id') or 0)==invoice.id),ZERO)
 return max(ZERO,total-used-credited)

def record_transaction(s,doc):
 # Internal pending state only, never committed as a new draft.
 if doc.status!='draft':raise HTTPException(400,'Transaksi sudah tercatat')
 if doc.kind=='depreciation':raise HTTPException(403,'Aset tetap dinonaktifkan')
 ensure_system_coas(s,doc.company_id)
 c=s.get(Company,doc.company_id)
 if c.locked_through and doc.date<=c.locked_through:raise HTTPException(400,'Periode sudah dikunci')
 p=json.loads(doc.payload);amount=dec(p.get('amount',0));qty=quantity_value(p.get('qty',0));item=form_id(p.get('item_id'));wh=int(doc.warehouse_id or 0);k=doc.kind;E=[]
 if k in ('sale_receipt','purchase_payment'):
  if amount<=0:raise HTTPException(400,'Nominal pembayaran harus lebih besar dari nol')
  invoice_id=int(p.get('invoice_id') or 0)
  if not invoice_id:raise HTTPException(400,'Pilih faktur outstanding untuk alokasi pembayaran')
  if invoice_id:
   invoice=owned(s,Document,invoice_id,doc.company_id)
   expected='sale' if k=='sale_receipt' else 'purchase'
   if invoice.kind!=expected or invoice.status!='posted' or invoice.party_id!=doc.party_id:raise HTTPException(400,'Faktur tidak sesuai pelanggan/pemasok atau belum tercatat')
   invoice_control=json.loads(invoice.payload or '{}').get('control_account') or ('1100' if k=='sale_receipt' else '2000')
   if account_for(s,doc.company_id,p.get('control_account') or invoice_control).id!=account_for(s,doc.company_id,invoice_control).id:raise HTTPException(400,'Akun Piutang/Hutang harus sama dengan akun pada faktur')
   if doc.date<invoice.date:raise HTTPException(400,'Tanggal pembayaran tidak boleh sebelum tanggal faktur')
   if amount>invoice_outstanding(s,doc.company_id,invoice):raise HTTPException(400,'Nominal melebihi sisa tagihan faktur')

 if k in ('cash_in','cash_out','bank_in','bank_out'):
  cash_code=account_for(s,doc.company_id,p.get('cash_bank_account') or ('1000' if k.startswith('cash') else '1010'),('cash','bank')).code
  counter_lines=p.get('counter_lines')
  if not isinstance(counter_lines,list) or not counter_lines:counter_lines=[{'account':p.get('account') or ('4000' if k.endswith('_in') else '6000'),'amount':str(amount)}]
  if len(counter_lines)>100:raise HTTPException(400,'Maksimal 100 baris akun lawan')
  counter=[]
  for line in counter_lines:
   code=str(line.get('account') or '').strip();value=dec(line.get('amount',0))
   a=account_for(s,doc.company_id,code)
   if account_type(a) in ('cash','bank','receivable','payable'):raise HTTPException(400,'Akun lawan Kas/Bank tidak boleh Kas, Bank, Piutang atau Hutang; gunakan modul khusus')
   if value<=0:raise HTTPException(400,'Setiap nominal akun lawan harus positif')
   counter.append((a.code,value))
  total=sum((v for _,v in counter),ZERO)
  if amount!=total:raise HTTPException(400,'Total akun lawan harus sama dengan nominal Kas/Bank')
  if k.endswith('_in'):E=[(cash_code,amount,0)]+[(code,0,v) for code,v in counter]
  else:E=[(code,v,0) for code,v in counter]+[(cash_code,0,amount)]
 elif k in ('sale','purchase','sale_return','purchase_return'):
  items=p.get('items',[])
  if not isinstance(items,list) or not items:raise HTTPException(400,'Tambahkan minimal satu baris barang atau jasa')
  subtotal=ZERO;tax=ZERO;cost_total=ZERO;inventory_lines={};cogs_lines={};income_lines={};expense_lines={}
  def item_key(line, default_wh):
   item=master(s,doc.company_id,'item',int(line.get('item_id') or 0))
   return (item.id,line_warehouse(line,default_wh) if json.loads(item.extra or '{}').get('type','goods')=='goods' else 0)
  if len({item_key(z,wh) for z in items})!=len(items):raise HTTPException(400,'Barang yang sama pada gudang yang sama cukup satu baris')
  original=None
  if k in ('sale_return','purchase_return'):
   source_id=int(p.get('source_id') or 0)
   original=owned(s,Document,source_id,doc.company_id)
   if original.kind!=('sale' if k=='sale_return' else 'purchase') or original.status!='posted':raise HTTPException(400,'Pilih faktur asal yang sudah tercatat')
   if doc.party_id!=original.party_id:raise HTTPException(400,'Pelanggan/pemasok harus sama dengan faktur asal')
   if doc.date<original.date:raise HTTPException(400,'Tanggal retur tidak boleh sebelum faktur')
   source_lines={item_key(z,original.warehouse_id):z for z in json.loads(original.payload).get('items',[])}
  invoice_discount=dec(p.get('invoice_discount',0)) if k in ('sale','purchase') else ZERO
  eligible=sum((dec(D(str(z.get('qty') or 0))*dec(z.get('price',0)))-dec(z.get('discount',0)) for z in items),ZERO)
  if invoice_discount<0 or invoice_discount>eligible:raise HTTPException(400,'Diskon faktur melebihi nilai bersih barang/jasa')
  remaining_discount=invoice_discount
  for line_index,line in enumerate(items):
   iid=int(line.get('item_id') or 0);x=master(s,doc.company_id,'item',iid)
   quantity=D(str(line.get('qty') or 0));price=dec(line.get('price'));rate=dec(line.get('tax_rate',0))
   if quantity<=0 or price<0 or rate not in (ZERO,D('11.00'),D('12.00')):raise HTTPException(400,'Qty, harga, atau tarif PPN tidak valid')
   # Use 0%, 11%, 12% as configurable nominal rate; tax regulations can require different effective bases.
   gross=dec(quantity*price);discount=dec(line.get('discount',0));base=gross-discount
   if discount<0 or discount>gross:raise HTTPException(400,'Diskon tidak boleh negatif atau melebihi subtotal')
   if invoice_discount and eligible:
    allocated=remaining_discount if line_index==len(items)-1 else min(remaining_discount,dec(invoice_discount*base/eligible))
    if allocated>base:raise HTTPException(400,'Diskon faktur tidak valid')
    base-=allocated;remaining_discount-=allocated
    line['posted_invoice_discount']=str(allocated)
   item_type,accounts=item_accounts(s,doc.company_id,x)
   if item_type not in ('goods','service'):raise HTTPException(400,'Tipe barang/jasa tidak valid')
   if original:
    sl=source_lines.get(item_key(line,wh))
    if not sl:raise HTTPException(400,'Barang retur tidak ditemukan pada faktur asal')
    returned=ZERO;returned_total=ZERO
    other=s.query(Document).filter_by(company_id=doc.company_id,kind=k,status='posted').all()
    for r in other:
     rp=json.loads(r.payload)
     if int(rp.get('source_id') or 0)==original.id:
      returned+=sum((D(str(z.get('qty') or 0)) for z in rp.get('items',[]) if item_key(z,r.warehouse_id)==item_key(line,wh)),D(0))
      returned_total+=sum((D(str(z.get('qty') or 0)) for z in rp.get('items',[]) if int(z.get('item_id') or 0)==iid),D(0))
    original_total=sum((D(str(z.get('qty') or 0)) for z in source_lines.values() if int(z.get('item_id') or 0)==iid),D(0))
    requested_total=sum((D(str(z.get('qty') or 0)) for z in items if int(z.get('item_id') or 0)==iid),D(0))
    if quantity+returned>D(str(sl.get('qty') or 0)) or requested_total+returned_total>original_total:raise HTTPException(400,'Jumlah retur melebihi faktur asal')
    expected_discount=dec(dec(sl.get('discount',0))*quantity/D(str(sl.get('qty'))))
    if price!=dec(sl.get('price')) or rate!=dec(sl.get('tax_rate',0)) or discount!=expected_discount:raise HTTPException(400,'Harga dan PPN retur harus sama dengan faktur asal')
    return_invoice_discount=dec(dec(sl.get('posted_invoice_discount',0))*quantity/D(str(sl.get('qty'))))
    base-=return_invoice_discount
    line['posted_invoice_discount']=str(return_invoice_discount)
   vat=dec(base*rate/D(100));subtotal+=base;tax+=vat
   if k in ('sale','sale_return'):
    code=accounts['income_account'];income_lines[code]=income_lines.get(code,ZERO)+base
   elif item_type=='service':
    code=accounts['expense_account'];expense_lines[code]=expense_lines.get(code,ZERO)+base
   if item_type=='goods':
    row_wh=line_warehouse(line,wh)
    if not row_wh:raise HTTPException(400,'Pilih gudang untuk barang persediaan')
    master(s,doc.company_id,'warehouse',row_wh)
    line['warehouse_id']=row_wh
    if k=='purchase':
     move(s,doc,iid,row_wh,quantity,base)
     code=accounts['inventory_account'];inventory_lines[code]=inventory_lines.get(code,ZERO)+base
    elif k=='sale':
     value=stockout(s,doc,iid,row_wh,quantity);cost_total+=value
     for bucket,code in ((cogs_lines,accounts['cogs_account']),(inventory_lines,accounts['inventory_account'])):bucket[code]=bucket.get(code,ZERO)+value
     line['posted_cost']=str(value)
    elif k=='sale_return':
     original_cost=dec(sl.get('posted_cost',0));original_qty=D(str(sl.get('qty')))
     value=dec(original_cost*quantity/original_qty)
     move(s,doc,iid,row_wh,quantity,value);cost_total+=value
     for bucket,code in ((cogs_lines,accounts['cogs_account']),(inventory_lines,accounts['inventory_account'])):bucket[code]=bucket.get(code,ZERO)+value
    elif k=='purchase_return':
     value=stockout(s,doc,iid,row_wh,quantity);cost_total+=value
     code=accounts['inventory_account'];inventory_lines[code]=inventory_lines.get(code,ZERO)+value
  amount=subtotal+tax
  cash_payment=bool(p.get('pay_cash')) and k in ('sale','purchase')
  control=account_for(s,doc.company_id,p.get('cash_bank_account') or '1000',('cash','bank')).code if cash_payment else account_for(s,doc.company_id,p.get('control_account') or ('1100' if k.startswith('sale') else '2000'),('receivable',) if k.startswith('sale') else ('payable',)).code
  p['amount']=str(amount);p['subtotal']=str(subtotal);p['tax']=str(tax);doc.payload=json.dumps(p)
  if k=='purchase':
   E=[(code,val,0) for code,val in inventory_lines.items()]+[(code,val,0) for code,val in expense_lines.items()]+[('1150',tax,0),(control,0,amount)]
  elif k=='sale':
   E=[(control,amount,0)]+[(code,0,val) for code,val in income_lines.items()]+[('2100',0,tax)]+[(code,val,0) for code,val in cogs_lines.items()]+[(code,0,val) for code,val in inventory_lines.items()]
  elif k=='sale_return':
   E=[('4010',subtotal,0),('2100',tax,0),(control,0,amount)]+[(code,val,0) for code,val in inventory_lines.items()]+[(code,0,val) for code,val in cogs_lines.items()]
  else:
   E=[(control,amount,0),('1150',0,tax)]+[(code,0,val) for code,val in expense_lines.items()]
   for code,val in inventory_lines.items():E.append((code,0,val))
   difference=subtotal-cost_total-sum(expense_lines.values(),ZERO)
   if difference>0:E.append(('1201',0,difference))
   elif difference<0:E.append(('1201',-difference,0))
 elif k=='sale_receipt':E=[(account_for(s,doc.company_id,p.get('bank','1010'),('cash','bank')).code,amount,0),(account_for(s,doc.company_id,p.get('control_account','1100'),('receivable',)).code,0,amount)]
 elif k=='purchase_payment':E=[(account_for(s,doc.company_id,p.get('control_account','2000'),('payable',)).code,amount,0),(account_for(s,doc.company_id,p.get('bank','1010'),('cash','bank')).code,0,amount)]
 elif k=='transfer':
  dst=form_id(p.get('to_warehouse'))
  selected_item=master(s,doc.company_id,'item',item)
  if json.loads(selected_item.extra or '{}').get('type','goods')!='goods':raise HTTPException(400,'Transfer gudang hanya untuk barang persediaan')
  if dst==wh:raise HTTPException(400,'Gudang asal dan tujuan harus berbeda')
  cost=stockout(s,doc,item,wh,qty);move(s,doc,item,dst,qty,cost);E=[]
 elif k=='adjust':
  selected_item=master(s,doc.company_id,'item',item)
  if json.loads(selected_item.extra or '{}').get('type','goods')!='goods':raise HTTPException(400,'Penyesuaian hanya untuk tipe Barang')
  adjustment=account_for(s,doc.company_id,p.get('adjustment_account') or '1201')
  if account_type(adjustment) in ('cash','bank','receivable','payable'):raise HTTPException(400,'Akun penyesuaian tidak boleh Kas, Bank, Piutang atau Hutang')
  inventory=item_accounts(s,doc.company_id,selected_item)[1]['inventory_account']
  if adjustment.id==coa(s,doc.company_id,inventory):raise HTTPException(400,'Akun penyesuaian harus berbeda dari akun persediaan')
  if qty==0:raise HTTPException(400,'Qty penyesuaian tidak boleh nol')
  if qty>0:
   if amount<0:raise HTTPException(400,'Nilai penyesuaian masuk tidak boleh negatif')
   cost=amount;move(s,doc,item,wh,qty,cost);E=[(inventory,cost,0),(adjustment.code,0,cost)]
  else:
   cost=stockout(s,doc,item,wh,-qty);E=[(adjustment.code,cost,0),(inventory,0,cost)]
 elif k=='journal':
  E=[(x['account'],dec(x.get('debit',0)),dec(x.get('credit',0))) for x in p.get('entries',[])]
  if not any(dr or cr for _,dr,cr in E):raise HTTPException(400,'Jurnal kosong')
 elif k=='depreciation':
  E=[('6100',amount,0),('1590',0,amount)]
 else:raise HTTPException(400,'Tipe dokumen tidak dikenali')
 if k not in ('transfer','journal') and amount<=0 and k!='adjust':raise HTTPException(400,'Nominal harus positif')
 if k=='journal' and not E:raise HTTPException(400,'Jurnal kosong')
 if k=='journal':
  for ent in p.get('entries',[]):
   acc=account_for(s,doc.company_id,ent['account'])
   if account_type(acc) in ('receivable','payable'):
    party=int(ent.get('party_id') or 0)
    if not party:raise HTTPException(400,'Jurnal piutang/hutang wajib memilih pelanggan/pemasok')
    master(s,doc.company_id,'customer' if account_type(acc)=='receivable' else 'supplier',party)
 lines(s,doc,E);doc.status='posted';s.flush()

KINDS={'cash_in':'Kas/Bank Masuk','cash_out':'Kas/Bank Keluar','bank_in':'Bank Masuk','bank_out':'Bank Keluar','sale':'Faktur Penjualan','sale_receipt':'Penerimaan Penjualan','sale_return':'Retur Penjualan','purchase':'Faktur Pembelian','purchase_payment':'Pembayaran Pembelian','purchase_return':'Retur Pembelian','transfer':'Transfer Gudang','adjust':'Penyesuaian Persediaan','journal':'Jurnal Umum'}
MASTER_KINDS={'coa':'COA','customer':'Pelanggan','supplier':'Pemasok','item':'Barang / Jasa','warehouse':'Gudang','unit':'Satuan','salesman':'Salesman'}
@app.get('/')
def home(req:Request,period:str='',s=Depends(db)):
 try:u=user(req,s)
 except HTTPException:return go('/login')
 role,stored=role_permissions(s,u)
 if not is_allowed(role,stored,'dashboard'):return go('/settings/plan')
 if welcome_pending(s,u):return go('/easy-start')
 cid=u.company_id;today=business_today();month=today.strftime('%Y-%m')
 docs=s.query(Document).filter_by(company_id=cid,status='posted').order_by(Document.date.desc(),Document.id.desc()).all()
 accounts={x.id:x for x in s.query(Master).filter_by(company_id=cid,kind='coa')}
 journals=s.query(Journal).filter_by(company_id=cid).all()
 def typ(j):return account_type(accounts[j.account_id]) if j.account_id in accounts else ''
 def net(j):return D(j.credit or 0)-D(j.debit or 0)
 sales=sum((net(j) for j in journals if typ(j) in ('income','contra_income')),ZERO)
 expenses=sum((-net(j) for j in journals if typ(j) in ('expense','cogs')),ZERO)
 receivables=sum((-net(j) for j in journals if typ(j)=='receivable'),ZERO)
 payables=sum((net(j) for j in journals if typ(j)=='payable'),ZERO)
 current=[j for j in journals if j.date and j.date.startswith(month)]
 current_sales=sum((net(j) for j in current if typ(j) in ('income','contra_income')),ZERO)
 current_expenses=sum((-net(j) for j in current if typ(j) in ('expense','cogs')),ZERO)
 expense_totals={}
 for j in current:
  if typ(j)=='expense':expense_totals[j.account_id]=expense_totals.get(j.account_id,ZERO)-net(j)
 top_expenses=sorted([{'name':accounts[k].name,'amount':v} for k,v in expense_totals.items() if v>0],key=lambda x:x['amount'],reverse=True)[:5]
 total_top=sum((x['amount'] for x in top_expenses),ZERO)
 for x in top_expenses:x['percent']=round(float(x['amount']/total_top*100),2) if total_top else 0
 # Aging estimate: allocate payments/credits to oldest invoices by party and control account.
 # Do not imply exact invoice settlement without an explicit payment-to-invoice link.
 parties={x.id:x.name for x in s.query(Master).filter_by(company_id=cid).filter(Master.kind.in_(['customer','supplier']))}
 due={'sale':[],'purchase':[]}
 for kind,control_type in (('sale','receivable'),('purchase','payable')):
  invoices=[d for d in docs if d.kind==kind and d.party_id]
  credits={}
  for j in journals:
   if typ(j)!=control_type:continue
   doc=s.get(Document,j.doc_id)
   if not doc or not doc.party_id or doc.kind==kind:continue
   key=(doc.party_id,j.account_id)
   change=net(j) if control_type=='receivable' else -net(j)
   credits[key]=credits.get(key,ZERO)+change
  for d in sorted(invoices,key=lambda d:(d.date,d.id)):
   payload=json.loads(d.payload or '{}');
   if payload.get('pay_cash'):continue
   control=payload.get('control_account') or ('1100' if kind=='sale' else '2000')
   try:account_id=coa(s,cid,control)
   except HTTPException:continue
   key=(d.party_id,account_id);gross=dec(payload.get('amount',0));available=max(ZERO,credits.get(key,ZERO));used=min(gross,available)
   credits[key]=available-used;remaining=gross-used
   try:due_date=date.fromisoformat(payload.get('due_date') or '')
   except ValueError:due_date=date.fromisoformat(d.date)+timedelta(days=30)
   if due_date<=today and remaining>0:
    due[kind].append({'name':parties.get(d.party_id,'—'),'number':d.number,'date':due_date.isoformat(),'amount':remaining})
  due[kind]=sorted(due[kind],key=lambda x:x['amount'],reverse=True)[:10]
 # Seven completed calendar days including today, only posted cash/bank movements.
 start=today-timedelta(days=6)
 cash_flow_days=[]
 for n in range(7):
  day=(start+timedelta(days=n)).isoformat()
  cash_flow_days.append({'date':day,'label':day[5:],'incoming':float(sum((dec(json.loads(d.payload or '{}').get('amount',0)) for d in docs if d.date==day and d.kind in ('cash_in','bank_in')),ZERO)),'outgoing':float(sum((dec(json.loads(d.payload or '{}').get('amount',0)) for d in docs if d.date==day and d.kind in ('cash_out','bank_out')),ZERO))})
 health,slow_stock=dashboard_insights(s,cid,today,docs,journals,accounts)
 visible_docs=[d for d in docs if is_allowed(role,stored,doc_module(d.kind)) or (role=='owner' and d.kind=='opening')]
 for k in ('sale','purchase'):
  if not is_allowed(role,stored,doc_module(k)):due[k]=[]
 if not is_allowed(role,stored,'reports/stock'):slow_stock=[]
 for check in health:
  if check['url']=='/reports/cashbank':check['url']='/reports/bank'
 health=[check for check in health if is_allowed(role,stored,check['url'].lstrip('/') if check['url']!='/#slow-stock' else 'reports/stock')]
 months=[{'label':f'{m:02d}','sales':float(sum((net(j) for j in journals if typ(j) in ('income','contra_income') and j.date and j.date[:7]==f'{today.year}-{m:02d}'),ZERO))} for m in range(1,13)]
 ui=dashboard_metrics(journals,typ,period,today)
 pro=is_pro(s,cid)
 recent=[]
 for d in visible_docs:
  if d.kind not in KINDS or d.date[:7]!=ui['period'] or d.date>ui['end']:continue
  if d.kind in ('transfer','adjust','sale_return','purchase_return') and not pro:continue
  payload=json.loads(d.payload or '{}')
  amount=payload.get('amount')
  if d.kind=='journal':amount=sum((dec(x.get('debit',0)) for x in payload.get('entries',[])),ZERO)
  recent.append(dict(number=d.number,kind=KINDS[d.kind],date=d.date,party=parties.get(d.party_id,''),amount=dec(amount) if amount is not None and d.kind!='transfer' else None,url=document_url(d)))
  if len(recent)>=6:break
 ui['recent']=recent
 company=s.get(Company,cid)
 show_easy_invite=role=='owner' and company.plan=='free' and not company.pro_until and not company.cutoff_date and not docs and not s.get(UserExperience,u.id)
 return page(req,s,'Dashboard',show_easy_invite=show_easy_invite,ui=ui,sales=sales,profit=sales-expenses,receivables=receivables,payables=payables,docs=visible_docs[:8],doc_kinds=KINDS,months=months,cash_flow_days=cash_flow_days,top_expenses=top_expenses,profit_month={'income':current_sales,'expenses':current_expenses,'profit':current_sales-current_expenses},overdue_receivables=due['sale'],overdue_payables=due['purchase'],health=health,slow_stock=slow_stock)
@app.get('/ui/search')
def ui_search(req:Request,q:str='',s=Depends(db)):
 u=user(req,s);role,stored=role_permissions(s,u)
 query=q.strip()[:120]
 if len(query)<2:return JSONResponse({'results':[]},headers={'Cache-Control':'no-store'})
 pro=is_pro(s,u.company_id)
 kinds=[k for k in KINDS if is_allowed(role,stored,doc_module(k)) and (pro or k not in ('transfer','adjust','sale_return','purchase_return'))]
 results=[]
 if kinds:
  for d in s.query(Document).filter(Document.company_id==u.company_id,Document.kind.in_(kinds),Document.status=='posted',func.lower(Document.number).contains(query.lower(),autoescape=True)).order_by(Document.date.desc(),Document.id.desc()).limit(12):
   results.append(dict(label=d.number,description=KINDS[d.kind]+' · '+d.date,url=document_url(d)))
 return JSONResponse({'results':results},headers={'Cache-Control':'no-store'})

def dashboard_insights(s,cid,today,docs,journals,accounts):
 # Read-only checks: never alter ledger or inventory.
 legacy_pending_count=s.query(Document).filter_by(company_id=cid,status='draft').count()
 balances={}
 for j in journals:
  balances[j.doc_id]=balances.get(j.doc_id,ZERO)+D(j.debit or 0)-D(j.credit or 0)
 unbalanced=sum(1 for amount in balances.values() if abs(amount)>D('0.01'))
 cash_balances={}
 for j in journals:
  a=accounts.get(j.account_id)
  if a and account_type(a) in ('cash','bank'):
   cash_balances[j.account_id]=cash_balances.get(j.account_id,ZERO)+D(j.debit or 0)-D(j.credit or 0)
 negative_cash=[accounts[i].name for i,v in cash_balances.items() if v<0]
 stocks=s.query(Stock).filter_by(company_id=cid).order_by(Stock.id).all()
 qty={};last_out={};last_move={}
 for st in stocks:
  key=(st.item_id,st.warehouse_id)
  qty[key]=qty.get(key,ZERO)+D(st.qty or 0)
  if st.qty<0:last_out[st.item_id]=max(last_out.get(st.item_id,''),st.date or '')
  last_move[st.item_id]=max(last_move.get(st.item_id,''),st.date or '')
 negatives=sum(1 for q in qty.values() if q<0)
 items={i.id:i for i in s.query(Master).filter_by(company_id=cid,kind='item').all()}
 total_by_item={}
 for (iid,wid),q in qty.items():total_by_item[iid]=total_by_item.get(iid,ZERO)+q
 cutoff=(today-timedelta(days=90)).isoformat()
 slow=[]
 for iid,q in total_by_item.items():
  if q<=0 or iid not in items:continue
  if json.loads(items[iid].extra or '{}').get('type','goods')=='service':continue
  last=last_out.get(iid)
  if not last or last<cutoff:
   slow.append({'code':items[iid].code,'name':items[iid].name,'qty':q,'last_sale':last or 'Belum pernah keluar'})
 slow=sorted(slow,key=lambda x:(-x['qty'],x['name']))[:10]
 health=[{'label':'Data lama belum tercatat','count':legacy_pending_count,'url':'/transactions'},
         {'label':'Jurnal tidak seimbang','count':unbalanced,'url':'/reports/journals'},
         {'label':'Saldo kas/bank negatif','count':len(negative_cash),'url':'/reports/cashbank'},
         {'label':'Stok gudang negatif','count':negatives,'url':'/reports/stock'},
         {'label':'Barang tidak terjual 90 hari','count':len(slow),'url':'/#slow-stock'}]
 return health,slow

IMPORT_KINDS={'coa':'COA','customer':'Pelanggan','supplier':'Pemasok','item':'Barang & Jasa'}
IMPORT_HEADERS={'coa':['kode','nama','tipe_akun'], 'customer':['kode','nama','telepon'], 'supplier':['kode','nama','telepon'], 'item':['kode','nama','jenis','akun_persediaan','akun_beban','akun_hpp','akun_pendapatan','harga_jual','satuan']}
COA_TYPES=set(COA_LABELS)

def import_template_bytes(kind):
 wb=Workbook();ws=wb.active;ws.title='Data '+kind
 ws.append(IMPORT_HEADERS[kind]);examples={'coa':['1020','Bank BCA','bank'],'customer':['C-001','Pelanggan Contoh','08123456789'],'supplier':['S-001','Pemasok Contoh','08123456789'],'item':['B-001','Produk Contoh','goods','1200','','5000','4000','150000','PCS']}
 ws.append(examples[kind]);ws.freeze_panes='A2';ws.auto_filter.ref=f'A1:{chr(64+len(IMPORT_HEADERS[kind]))}2'
 for cell in ws[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='176A47');cell.alignment=Alignment(wrap_text=True)
 for col in ws.columns:ws.column_dimensions[col[0].column_letter].width=max(18,min(32,max(len(str(c.value or '')) for c in col)+4))
 info=wb.create_sheet('Petunjuk');info.append(['Petunjuk impor master']);info.append(['Hapus baris contoh sebelum impor data nyata.']);info.append(['Kode wajib unik per perusahaan dan jenis master.']);info.append(['Baris kosong diabaikan; jika ada kesalahan, tidak ada data yang disimpan.']);info.append(['Jenis barang: goods atau service. Tipe akun mengikuti pilihan COA.']);info.append(['Kolom akun barang/jasa opsional, gunakan kode COA yang sudah terdaftar.']);info.column_dimensions['A'].width=105
 if kind=='coa':
  info.append(['Tipe akun (isi kode persis seperti berikut):'])
  for code,label in COA_LABELS.items():info.append([code,label])
  info.column_dimensions['B'].width=48
 out=io.BytesIO();wb.save(out);return out.getvalue()

@app.get('/masters/{kind}/template.xlsx')
def master_import_template(req:Request,kind:str,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','masters/'+kind)
 if kind not in IMPORT_KINDS:raise HTTPException(404)
 if not is_pro(s,u.company_id):raise HTTPException(403,'Template dan impor Excel hanya tersedia di PRO')
 return Response(import_template_bytes(kind),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':f'attachment; filename="template_{kind}.xlsx"'})

@app.post('/masters/{kind}/import')
async def master_import(req:Request,kind:str,file:UploadFile=File(...),s=Depends(db)):
 u=user(req,s)
 if not is_pro(s,u.company_id):raise HTTPException(403,'Impor Excel hanya tersedia di PRO')
 authorize(s,u,'create','masters/'+kind)
 if kind not in IMPORT_KINDS:raise HTTPException(404)
 raw=await file.read(2_000_001)
 if len(raw)>2_000_000:raise HTTPException(400,'Ukuran Excel maksimal 2 MB')
 try:wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
 except Exception:raise HTTPException(400,'File harus berupa Excel .xlsx yang valid')
 ws=wb.worksheets[0];headers=[str(c.value or '').strip().lower() for c in next(ws.iter_rows(max_row=1))]
 if headers!=IMPORT_HEADERS[kind]:raise HTTPException(400,'Header Excel tidak cocok dengan template '+kind)
 existing={x.code for x in s.query(Master).filter_by(company_id=u.company_id,kind=kind)}
 coa_lookup={x.code:x for x in s.query(Master).filter_by(company_id=u.company_id,kind='coa')}
 prepared=[];seen=set();errors=[]
 for index,row in enumerate(ws.iter_rows(min_row=2,values_only=True),start=2):
  if not any(v is not None and str(v).strip() for v in row):continue
  if index>1001:errors.append('Maksimal 1000 baris data');break
  vals=[str(v).strip() if v is not None else '' for v in row[:len(headers)]]
  vals+=['']*(len(headers)-len(vals));code,name=vals[:2]
  if not code or not name or len(code)>60 or len(name)>180:errors.append(f'Baris {index}: kode/nama kosong atau terlalu panjang');continue
  if code in existing or code in seen:errors.append(f'Baris {index}: kode {code} sudah ada/duplikat');continue
  seen.add(code);extra={}
  if kind in ('customer','supplier'):extra={'phone':vals[2][:50]}
  if kind=='coa':
   typ=vals[2].lower()
   if typ not in COA_TYPES:errors.append(f'Baris {index}: tipe akun tidak valid');continue
   extra={'type':typ}
  elif kind=='item':
   typ=(vals[2] or 'goods').lower()
   if typ not in ('goods','service'):errors.append(f'Baris {index}: jenis harus goods/service');continue
   extra={'type':typ}
   try:
    extra['sale_price']=str(dec(vals[7])) if vals[7] else '0'
    if dec(extra['sale_price'])<0:raise ValueError()
   except Exception:errors.append(f'Baris {index}: harga jual tidak valid');continue
   extra['unit']=vals[8] if len(vals)>8 else ''
   if extra['unit'] and not s.query(Master).filter_by(company_id=u.company_id,kind='unit',code=extra['unit']).first():errors.append(f'Baris {index}: satuan {extra["unit"]} belum terdaftar');continue
   for key,val,allowed in zip(['inventory_account','expense_account','cogs_account','income_account'],vals[3:7],[('asset',),('expense',),('cogs',),('income',)]):
    if not val:continue
    account=coa_lookup.get(val)
    if not account or account_type(account) not in allowed:errors.append(f'Baris {index}: akun {key} ({val}) tidak sesuai COA');continue
    extra[key]=val
  prepared.append(Master(company_id=u.company_id,kind=kind,code=code,name=name,extra=json.dumps(extra)))
 wb.close()
 if errors:raise HTTPException(400,'Impor dibatalkan, tidak ada data tersimpan. '+ '; '.join(errors[:12]))
 if not prepared:raise HTTPException(400,'Tidak ada baris data untuk diimpor')
 enforce_master_limit(s,u.company_id,kind,len(prepared))
 s.add_all(prepared);audit(s,u,'import',kind,0,f'{len(prepared)} master dari Excel');s.commit()
 return go('/masters/'+kind+'?imported='+str(len(prepared)))

@app.get('/register')
def regpage(req:Request,s=Depends(db)):return page(req,s,'Daftar')
@app.post('/register')
def register(req:Request,name:str=Form(...),email:str=Form(...),password:str=Form(...),company:str=Form(...),whatsapp:str=Form(''),s=Depends(db)):
 # Validate before creating the company or account; never echo a submitted password.
 email=email.lower().strip()
 def invalid(message,status=400):
  response=page(req,s,'Daftar',registration_error=message,registration_values={'name':name[:120],'company':company[:150],'email':email[:200],'whatsapp':whatsapp[:30]})
  response.status_code=status;response.headers['Cache-Control']='no-store';return response
 try:
  phone=bill.whatsapp(whatsapp)
 except ValueError:
  return invalid('Isi nomor WhatsApp yang valid, misalnya 081234567890 atau +6281234567890.')
 if len(password)<10:return invalid('Password minimal 10 karakter.')
 if not name.strip() or not company.strip():return invalid('Nama dan perusahaan wajib diisi.')
 if s.query(User).filter_by(email=email).first():return invalid('Email sudah terdaftar.')
 c=Company(name=company[:150]);s.add(c);s.flush();u=User(name=name[:120],email=email,password=ph.hash(password),company_id=c.id,whatsapp=phone);s.add(u);seed(s,c.id);s.flush();s.add(UserExperience(user_id=u.id,state='pending',mode='complete',new_account=True));usage(s,u,'register');usage(s,u,'login');s.commit();req.session.clear();req.session['uid']=u.id;return go('/')
@app.get('/login')
def loginpage(req:Request,s=Depends(db)):return page(req,s,'Login')
@app.post('/login')
def login(req:Request,email:str=Form(...),password:str=Form(...),s=Depends(db)):
 u=s.query(User).filter_by(email=email.lower().strip()).first()
 if not u:raise HTTPException(401,'Email atau password salah')
 try:valid=ph.verify(u.password,password)
 except Exception:valid=False
 if not valid:raise HTTPException(401,'Email atau password salah')
 if u.suspended:raise HTTPException(403,'Akun ditangguhkan, hubungi admin')
 usage(s,u,'login');usage(s,u,'login_return');s.commit();req.session.clear();req.session['uid']=u.id;return go('/account/password' if u.must_change_password else '/')
@app.post('/logout')
def logout(req:Request):req.session.clear();return go('/login')
# Presets are recommendations; existing accounts are never overwritten.
COA_PRESETS={
 'general':('Umum / General', [('1020','Bank Operasional','bank'),('4200','Pendapatan Lain-lain','income'),('6200','Beban Administrasi','expense'),('6300','Beban Listrik dan Air','expense')]),
 'dagang':('Perdagangan / Toko', [('1110','Piutang Kartu / Marketplace','receivable'),('1210','Persediaan Barang Dagang','asset'),('4100','Penjualan Barang Dagang','income'),('5010','HPP Barang Dagang','cogs'),('6110','Beban Sewa Toko','expense'),('6120','Beban Pengiriman','expense')]),
 'jasa':('Usaha Jasa', [('4110','Pendapatan Jasa','income'),('1120','Piutang Jasa','receivable'),('6210','Beban Tenaga Kerja','expense'),('6220','Beban Perlengkapan','expense'),('6230','Beban Transportasi','expense')]),
 'kontraktor':('Kontraktor / Proyek', [('1130','Piutang Termin Proyek','receivable'),('1230','Pekerjaan Dalam Proses','asset'),('2110','Uang Muka Pelanggan','liability'),('4120','Pendapatan Proyek','income'),('5020','HPP Material Proyek','cogs'),('5030','HPP Subkontraktor','cogs'),('6240','Beban Operasional Proyek','expense')]),
 'kuliner':('Kuliner / Restoran', [('1220','Persediaan Bahan Baku','asset'),('4130','Penjualan Makanan dan Minuman','income'),('5040','HPP Bahan Baku','cogs'),('6250','Beban Kemasan','expense'),('6260','Beban Gas dan Dapur','expense')]),
 'manufaktur':('Produksi / Manufaktur', [('1240','Bahan Baku','asset'),('1250','Barang Dalam Proses','asset'),('1260','Barang Jadi','asset'),('4140','Penjualan Produk Jadi','income'),('5050','HPP Produksi','cogs'),('6270','Beban Pemeliharaan Mesin','expense')]),
 'online':('Online Shop / Marketplace', [('1140','Piutang Marketplace','receivable'),('4150','Penjualan Marketplace','income'),('5060','HPP Produk Online','cogs'),('6280','Beban Admin Marketplace','expense'),('6290','Beban Iklan Digital','expense')]),
 'profesional':('Konsultan / Profesional', [('4160','Pendapatan Konsultasi','income'),('4170','Pendapatan Retainer','income'),('6310','Beban Software dan Langganan','expense'),('6320','Beban Honor Tenaga Ahli','expense')]),
 'properti':('Sewa Properti', [('1270','Uang Muka Sewa Dibayar','asset'),('2120','Pendapatan Sewa Diterima Dimuka','liability'),('4180','Pendapatan Sewa','income'),('6330','Beban Pemeliharaan Properti','expense')]),
}

@app.post('/masters/coa/preset')
async def apply_coa_preset(req:Request,s=Depends(db)):
 u=user(req,s);authorize(s,u,'create','masters/coa')
 form=await req.form();key=str(form.get('preset',''))
 if key not in COA_PRESETS:raise HTTPException(400,'Jenis usaha tidak valid')
 ensure_system_coas(s,u.company_id)
 existing={a.code for a in s.query(Master).filter_by(company_id=u.company_id,kind='coa').all()}
 added=0
 for code,name,typ in COA_PRESETS[key][1]:
  if code in existing:continue
  s.add(Master(company_id=u.company_id,kind='coa',code=code,name=name,extra=json.dumps({'type':typ})));added+=1
 audit(s,u,'preset','coa',0,f'{key}: {added} akun baru');s.commit()
 return go('/masters/coa?preset_added='+str(added))

IMPORT_DOCUMENT_HEADERS={'cash_in':['nomor','tanggal','nominal','akun_kas_bank','akun_lawan','keterangan'],'cash_out':['nomor','tanggal','nominal','akun_kas_bank','akun_lawan','keterangan'],'journal':['nomor','tanggal','akun','debit','kredit','keterangan']}
INVOICE_IMPORT_FIELDS=['nomor','tanggal','kode_pihak','kode_barang','kode_gudang','qty','harga','diskon_baris','ppn','akun_piutang_hutang','jatuh_tempo','pembayaran','akun_kas_bank','diskon_faktur','keterangan']
IMPORT_DOCUMENT_HEADERS.update({k:INVOICE_IMPORT_FIELDS+(['kode_salesman'] if k=='sale' else []) for k in ('sale','purchase')})

def transaction_template(kind):
 wb=Workbook();ws=wb.active;ws.title='Data Transaksi';ws.append(IMPORT_DOCUMENT_HEADERS[kind])
 if kind=='journal':
  ws.append(['JU-001','2026-11-21','6000',100000,0,'Beban operasional']);ws.append(['JU-001','2026-11-21','1000',0,100000,'Beban operasional'])
 elif kind in ('sale','purchase'):
  example=['FPJ-001' if kind=='sale' else 'FPB-001','2026-11-21','C-001' if kind=='sale' else 'S-001','B-001','GD-01',2,100000,0,11,'1100' if kind=='sale' else '2000','2026-12-21','kredit','',0,'Contoh faktur']
  if kind=='sale':example.append('')
  ws.append(example)
  second=example.copy();second[3]='B-002';second[4]='GD-02';ws.append(second)
 else:ws.append(['KB-001','2026-11-21',100000,'1000','4000' if kind=='cash_in' else '6000','Contoh transaksi'])
 ws.freeze_panes='A2'
 for c in ws[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='176A47')
 for col in ws.columns:ws.column_dimensions[col[0].column_letter].width=23
 info=wb.create_sheet('Petunjuk');info.append(['HAPUS baris contoh sebelum impor data sendiri.']);info.append(['Simpan sebagai XLSX; maksimal 2 MB dan 1000 baris.']);info.append(['Nomor harus unik. Jurnal: nomor sama untuk beberapa baris debit/kredit, jumlah harus seimbang.']);info.append(['Seluruh transaksi valid langsung tercatat; jurnal/mutasi stok dibuat otomatis.']);info.append(['Tanggal: DD/MM/YYYY atau YYYY-MM-DD. Akun kas/bank wajib bertipe cash atau bank.']);info.append(['Akun piutang/hutang pada impor jurnal belum didukung karena membutuhkan relasi pelanggan/pemasok.']);info.column_dimensions['A'].width=115
 if kind in ('sale','purchase'):
  for tip in [
   'Satu nomor faktur boleh memiliki beberapa baris barang dan gudang. Ulangi kolom header faktur secara identik.',
   'kode_pihak: kode pelanggan untuk penjualan, kode pemasok untuk pembelian.',
   'kode_barang, kode_gudang, kode_pihak dan kode COA harus terdaftar pada master perusahaan.',
   'Gudang wajib untuk barang stok, boleh kosong untuk jasa. Satu barang/gudang satu baris.',
   'Isi qty > 0, harga dan diskon >= 0, PPN hanya 0, 11, 12 (bukan 0,11).',
   'pembayaran: kredit atau tunai; tunai wajib akun_kas_bank. Diskon faktur diulang, bukan dijumlah antarbaris.',
   'Jatuh tempo dan kode salesman (khusus penjualan) opsional. Tanggal DD/MM/YYYY atau YYYY-MM-DD.',
   'Gunakan format teks untuk kode yang memiliki nol di depan. Impor batal seluruhnya apabila ada kesalahan.',
   'Nomor faktur tidak boleh sudah digunakan di aplikasi. Periksa stok, tanggal dan akun sebelum impor. Jika satu transaksi gagal, semua dibatalkan.']:
   info.append([tip])
 b=io.BytesIO();wb.save(b);return b.getvalue()

def invoice_import_docs(s,cid,kind,parsed):
 grouped={}
 def lookup(master_kind,code,required=True):
  code=str(code or '').strip()
  if not code and not required:return None
  obj=s.query(Master).filter_by(company_id=cid,kind=master_kind,code=code).first()
  if not obj:raise HTTPException(400,f'Kode {master_kind} {code or "(kosong)"} tidak ditemukan')
  return obj
 for idx,num,dt,v in parsed:
  try:
   party=lookup('customer' if kind=='sale' else 'supplier',v[2])
   item=lookup('item',v[3]);goods=json.loads(item.extra or '{}').get('type','goods')=='goods'
   warehouse=lookup('warehouse',v[4],goods)
   qty=quantity_value(v[5]);price=dec(v[6]);discount=dec(v[7]);tax=dec(v[8])
   if qty<=0 or price<0 or discount<0 or discount>dec(qty*price) or tax not in (ZERO,D('11'),D('12')):raise HTTPException(400,'Qty, harga, diskon atau PPN tidak valid')
   control=account_for(s,cid,str(v[9] or ('1100' if kind=='sale' else '2000')).strip(),('receivable',) if kind=='sale' else ('payable',)).code
   due=transaction_date(v[10]) if v[10] else ''
   payment=str(v[11] or 'kredit').strip().lower()
   if payment not in ('kredit','tunai'):raise HTTPException(400,'Pembayaran harus kredit atau tunai')
   pay_cash=payment=='tunai'
   bank=account_for(s,cid,str(v[12] or '').strip(),('cash','bank')).code if pay_cash else ''
   inv_discount=dec(v[13]);memo=str(v[14] or '')[:1000]
   if inv_discount<0:raise HTTPException(400,'Diskon faktur tidak boleh negatif')
   salesman=lookup('salesman',v[15],False) if kind=='sale' else None
   p={'control_account':control,'due_date':due,'pay_cash':pay_cash,'cash_bank_account':bank,'invoice_discount':str(inv_discount),'salesman_id':salesman.id if salesman else 0}
   head=(dt,party.id,memo,p)
   g=grouped.setdefault(num,{'head':head,'items':[],'keys':set(),'net':ZERO})
   if g['head']!=head:raise HTTPException(400,'Kolom header berbeda dalam satu faktur')
   wid=warehouse.id if warehouse else 0
   key=(item.id,wid if goods else 0)
   if key in g['keys']:raise HTTPException(400,'Barang yang sama pada gudang yang sama cukup satu baris')
   g['keys'].add(key);g['net']+=dec(qty*price)-discount
   g['items'].append({'item_id':item.id,'warehouse_id':wid,'qty':str(qty),'price':str(price),'discount':str(discount),'tax_rate':str(tax)})
  except HTTPException as exc:raise HTTPException(exc.status_code,f'Baris {idx}: {exc.detail}') from exc
 prepared=[]
 for num,g in grouped.items():
  unique_document_number(s,cid,num)
  dt,party,memo,p=g['head']
  if dec(p['invoice_discount'])>g['net']:raise HTTPException(400,f'Faktur {num}: diskon faktur melebihi subtotal')
  p['items']=g['items']
  prepared.append(Document(company_id=cid,kind=kind,number=num,date=dt,party_id=party,memo=memo,payload=json.dumps(p)))
 return prepared

@app.get('/documents/{kind}/template.xlsx')
def document_excel_template(req:Request,kind:str,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view',doc_module(kind))
 if kind not in IMPORT_DOCUMENT_HEADERS:raise HTTPException(404)
 if not is_pro(s,u.company_id):raise HTTPException(403,'Impor Excel transaksi hanya tersedia pada PRO')
 return Response(transaction_template(kind),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':f'attachment; filename="template_{kind}.xlsx"'})

@app.post('/documents/{kind}/import')
async def import_documents(req:Request,kind:str,file:UploadFile=File(...),s=Depends(db)):
 u=user(req,s);authorize(s,u,'create',doc_module(kind))
 if kind not in IMPORT_DOCUMENT_HEADERS:raise HTTPException(404)
 if not is_pro(s,u.company_id):raise HTTPException(403,'Impor Excel transaksi hanya tersedia pada PRO')
 if not (file.filename or '').lower().endswith('.xlsx'):raise HTTPException(400,'Gunakan berkas XLSX')
 data=await file.read(2*1024*1024+1)
 if len(data)>2*1024*1024:raise HTTPException(400,'Ukuran maksimal 2 MB')
 try:wb=load_workbook(io.BytesIO(data),read_only=True,data_only=True);ws=wb.active
 except Exception:raise HTTPException(400,'Berkas Excel tidak valid')
 rows=ws.iter_rows(values_only=True);header=next(rows,None)
 if not header or [str(v or '').strip().lower() for v in header[:len(IMPORT_DOCUMENT_HEADERS[kind])]]!=IMPORT_DOCUMENT_HEADERS[kind]:raise HTTPException(400,'Kolom Excel tidak cocok dengan template')
 parsed=[]
 for index,row in enumerate(rows,2):
  if not any(v is not None and str(v).strip() for v in row):continue
  if len(parsed)>=1000:raise HTTPException(400,'Maksimal 1000 baris')
  values=list(row[:len(IMPORT_DOCUMENT_HEADERS[kind])]);values+=['']*(len(IMPORT_DOCUMENT_HEADERS[kind])-len(values))
  number=str(values[0] or '').strip();dt=values[1]
  try:dt=iso_date(dt)
  except ValueError:raise HTTPException(400,f'Baris {index}: tanggal harus DD/MM/YYYY atau YYYY-MM-DD')
  if not number or len(number)>60 or number.upper().startswith('OPEN-'):raise HTTPException(400,f'Baris {index}: nomor tidak valid')
  parsed.append((index,number,dt,values))
 wb.close()
 if not parsed:raise HTTPException(400,'Excel tidak berisi data')
 lock_company_ledger(s,u.company_id)
 if not is_pro(s,u.company_id):raise HTTPException(403,'Impor Excel transaksi hanya tersedia pada PRO')
 existing={v[0] for v in s.query(Document.number).filter_by(company_id=u.company_id).all()}
 prepared=[]
 if kind in ('sale','purchase'):
  prepared=invoice_import_docs(s,u.company_id,kind,parsed)
 elif kind=='journal':
  grouped={}
  for idx,num,dt,v in parsed:
   account=str(v[2] or '').strip();a=account_for(s,u.company_id,account)
   if account_type(a) in ('receivable','payable'):raise HTTPException(400,f'Baris {idx}: akun piutang/hutang memerlukan pelanggan/pemasok; masukkan manual')
   dr=dec(v[3]);cr=dec(v[4])
   if dr<0 or cr<0 or (dr>0 and cr>0) or (dr==0 and cr==0):raise HTTPException(400,f'Baris {idx}: debit/kredit tidak valid')
   g=grouped.setdefault(num,{'date':dt,'memo':str(v[5] or '')[:1000],'entries':[]})
   if g['date']!=dt:raise HTTPException(400,f'Baris {idx}: tanggal berbeda dalam jurnal {num}')
   g['entries'].append({'account':account,'debit':str(dr),'credit':str(cr),'party_id':0})
  for num,g in grouped.items():
   if num in existing:raise HTTPException(400,f'Nomor {num} sudah digunakan')
   if sum((dec(e['debit'])-dec(e['credit']) for e in g['entries']),ZERO)!=0:raise HTTPException(400,f'Jurnal {num} tidak seimbang')
   if len(g['entries'])<2:raise HTTPException(400,f'Jurnal {num} minimal dua baris')
   prepared.append(Document(company_id=u.company_id,kind=kind,number=num,date=g['date'],memo=g['memo'],payload=json.dumps({'entries':g['entries']})))
 else:
  seen=set()
  for idx,num,dt,v in parsed:
   if num in existing or num in seen:raise HTTPException(400,f'Baris {idx}: nomor duplikat {num}')
   seen.add(num);amount=dec(v[2]);cash_code=str(v[3] or '').strip();other=str(v[4] or '').strip()
   if amount<=0:raise HTTPException(400,f'Baris {idx}: nominal harus positif')
   account_for(s,u.company_id,cash_code,('cash','bank'));a=account_for(s,u.company_id,other)
   if account_type(a) in ('cash','bank','receivable','payable'):raise HTTPException(400,f'Baris {idx}: akun lawan tidak sesuai')
   prepared.append(Document(company_id=u.company_id,kind=kind,number=num,date=dt,memo=str(v[5] or '')[:1000],payload=json.dumps({'amount':str(amount),'cash_bank_account':cash_code,'account':other})))
 # One database transaction for the entire workbook; chronological order for cost calculation.
 try:
  for d in sorted(prepared,key=lambda x:x.date):
   enforce_document_limit(s,u.company_id,d.kind,d.date)
   s.add(d);s.flush()
   try:record_with_replay(s,u,d)
   except HTTPException as exc:raise HTTPException(exc.status_code,f'Impor dibatalkan, dokumen {d.number}: {exc.detail}') from exc
   audit(s,u,'record','document',d.id,d.number)
  audit(s,u,'import','document',0,f'{kind}: {len(prepared)} transaksi tercatat')
  s.commit()
 except Exception:
  s.rollback();raise
 return go('/documents/'+kind+'?imported='+str(len(prepared)))

@app.get('/masters/{kind}')
def masters(req:Request,kind:str,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','masters/'+kind)
 if kind not in MASTER_KINDS:raise HTTPException(404)
 if kind in ('coa','item'):ensure_system_coas(s,u.company_id);s.commit()
 items=s.query(Master).filter_by(company_id=u.company_id,kind=kind).order_by(Master.code).all()
 return page(req,s,MASTER_KINDS[kind],items=items,kind=kind,kind_label=MASTER_KINDS[kind],accounts=s.query(Master).filter_by(company_id=u.company_id,kind='coa').order_by(Master.code).all(),opening_warehouses=s.query(Master).filter_by(company_id=u.company_id,kind='warehouse').all(),units=s.query(Master).filter_by(company_id=u.company_id,kind='unit').order_by(Master.name).all(),master_summary=master_summaries(s,u.company_id,kind,items),coa_balances=coa_balance_summaries(s,u.company_id,items) if kind=='coa' else {},coa_presets=COA_PRESETS if kind=='coa' else {})

def coa_balance_summaries(s,cid,items):
 totals={a.id:ZERO for a in items}
 for aid,debit,credit in s.query(Journal.account_id,func.sum(Journal.debit),func.sum(Journal.credit)).filter_by(company_id=cid).group_by(Journal.account_id):
  if aid in totals:
   account=next(a for a in items if a.id==aid)
   net=dec(debit)-dec(credit)
   totals[aid]= -net if account_type(account) in ('liability','equity','income','contra_asset','payable') else net
 return totals

def master_summaries(s,cid,kind,items):
 result={x.id:{'balance':ZERO,'qty':ZERO} for x in items}
 if kind=='item':
  for item_id,qty in s.query(Stock.item_id,func.sum(Stock.qty)).filter_by(company_id=cid).group_by(Stock.item_id):
   if item_id in result:result[item_id]['qty']=qty or ZERO
 elif kind in ('customer','supplier'):
  account_ids={x.id:account_type(x) for x in s.query(Master).filter_by(company_id=cid,kind='coa').all()}
  wanted='receivable' if kind=='customer' else 'payable'
  for j,jp in s.query(Journal,JournalParty).join(JournalParty,JournalParty.journal_id==Journal.id).filter(Journal.company_id==cid,JournalParty.company_id==cid):
   if jp.party_id in result and account_ids.get(j.account_id)==wanted:
    result[jp.party_id]['balance']+=dec(j.debit)-dec(j.credit) if kind=='customer' else dec(j.credit)-dec(j.debit)
 return result

@app.get('/masters/{kind}/{mid}')
def master_detail(req:Request,kind:str,mid:int,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','masters/'+kind)
 if kind not in MASTER_KINDS:raise HTTPException(404)
 x=master(s,u.company_id,kind,mid)
 return page(req,s,'Detail '+MASTER_KINDS[kind],kind=kind,kind_label=MASTER_KINDS[kind],detail_master=x,accounts=s.query(Master).filter_by(company_id=u.company_id,kind='coa').order_by(Master.code).all(),opening_warehouses=s.query(Master).filter_by(company_id=u.company_id,kind='warehouse').all(),opening_values=opening_values(s,u.company_id,x),units=s.query(Master).filter_by(company_id=u.company_id,kind='unit').order_by(Master.name).all())

def opening_values(s,cid,x):
 d=s.query(Document).filter_by(company_id=cid,number=f'OPEN-{x.kind.upper()}-{x.id}').first()
 if not d:return {'amount':'0','qty':'0','unit_cost':'0','warehouse_id':0}
 p=json.loads(d.payload or '{}');return {'amount':p.get('amount','0'),'qty':p.get('qty','0'),'unit_cost':p.get('unit_cost','0'),'warehouse_id':d.warehouse_id or 0}

def opening_balance(s,u,x,amount,qty=ZERO,unit_cost=ZERO,warehouse_id=0):
 """One auditable opening document per master; replacement is atomic and blocks later stock moves."""
 c=s.get(Company,u.company_id)
 if not c.cutoff_date:raise HTTPException(400,'Atur Tanggal Mulai Pakai di Pengaturan terlebih dahulu')
 if x.kind=='coa' and account_type(x) in ('receivable','payable'):
  if amount:raise HTTPException(400,'Saldo awal Piutang/Hutang harus melalui master pelanggan/pemasok')
  return
 if x.kind=='coa' and account_type(x) in ('income','contra_income','cogs','expense') and amount:
  raise HTTPException(400,'Saldo awal pendapatan dan beban tidak diizinkan; gunakan akun neraca')
 if x.kind=='item' and json.loads(x.extra or '{}').get('type','goods')!='goods':
  if amount or qty:raise HTTPException(400,'Saldo awal stok hanya untuk barang, bukan jasa')
  return
 if amount<0:raise HTTPException(400,'Saldo awal tidak boleh negatif')
 if x.kind=='item' and (qty<0 or unit_cost<0):raise HTTPException(400,'Stok awal dan harga pokok tidak boleh negatif')
 if x.kind in ('customer','supplier') and amount<0:raise HTTPException(400,'Saldo awal pelanggan/pemasok tidak boleh negatif')
 if x.kind=='item':amount=dec(qty*unit_cost)
 number=f'OPEN-{x.kind.upper()}-{x.id}'
 old=s.query(Document).filter_by(company_id=u.company_id,number=number).first()
 opening_date=old.date if old else c.cutoff_date
 if old and old.kind!='opening':raise HTTPException(409,'Nomor saldo awal telah digunakan oleh transaksi lain')
 # Saving unchanged opening values should never rewrite history.
 if old:
  previous=json.loads(old.payload or '{}')
  if (dec(previous.get('amount',0))==amount and D(str(previous.get('qty',0)))==D(qty)
      and D(str(previous.get('unit_cost',0)))==D(unit_cost) and (old.warehouse_id or 0)==(warehouse_id if x.kind=='item' else 0)):
   return
 elif not amount and not qty:return
 if c.locked_through and opening_date<=c.locked_through:raise HTTPException(400,'Saldo awal berada dalam periode terkunci')
 if x.kind=='item':
  later=s.query(Stock).filter(Stock.company_id==u.company_id,Stock.item_id==x.id)
  if old:later=later.filter(Stock.doc_id!=old.id)
  if later.first():raise HTTPException(400,'Barang sudah memiliki mutasi; gunakan penyesuaian persediaan untuk mengoreksi saldo awal')
 if old:
  s.query(JournalParty).filter(JournalParty.journal_id.in_(s.query(Journal.id).filter_by(doc_id=old.id))).delete(synchronize_session=False)
  s.query(Journal).filter_by(doc_id=old.id).delete()
  s.query(Stock).filter_by(doc_id=old.id).delete()
  s.delete(old);s.flush()
 if not amount and not qty:return
 if x.kind=='item' and not warehouse_id:raise HTTPException(400,'Pilih gudang untuk saldo awal barang')
 doc=Document(company_id=u.company_id,kind='opening',number=number,date=opening_date,party_id=x.id if x.kind in ('customer','supplier') else None,warehouse_id=warehouse_id if x.kind=='item' else None,status='posted',memo=f'Saldo awal {x.kind}: {x.name}',payload=json.dumps({'master_id':x.id,'amount':str(amount),'qty':str(qty),'unit_cost':str(unit_cost)}))
 s.add(doc);s.flush()
 if x.kind=='coa':
  if account_type(x)=='equity' and (x.code=='3090' or system_code(x)=='3090'):raise HTTPException(400,'Opening Balance Equity tidak dapat diisi saldo awal langsung')
  account=x
 elif x.kind=='customer':account=account_for(s,u.company_id,'1100',('receivable',))
 elif x.kind=='supplier':account=account_for(s,u.company_id,'2000',('payable',))
 else:
  master(s,u.company_id,'warehouse',warehouse_id)
  _,accts=item_accounts(s,u.company_id,x);account=account_for(s,u.company_id,accts['inventory_account'],('asset',))
  move(s,doc,x.id,warehouse_id,qty,amount)
 opening=account_for(s,u.company_id,'3090',('equity',))
 typ=account_type(account)
 credit_normal=typ in ('equity','liability','payable','contra_asset','contra_income')
 primary_debit=ZERO if credit_normal else amount
 primary_credit=amount if credit_normal else ZERO
 for acc,dr,cr in ((account,primary_debit,primary_credit),(opening,primary_credit,primary_debit)):
  if not dr and not cr:continue
  j=Journal(company_id=u.company_id,doc_id=doc.id,date=doc.date,account_id=acc.id,debit=dr,credit=cr,memo=doc.memo);s.add(j);s.flush()
  if acc.id==account.id and x.kind in ('customer','supplier'):
   s.add(JournalParty(journal_id=j.id,company_id=u.company_id,party_id=x.id))
 audit(s,u,'opening_balance',x.kind,x.id,str(amount))

async def master_extra(req,kind):
 f=await req.form()
 if kind=='coa':
  typ=f.get('account_type') or 'asset'
  if typ not in ('cash','bank','receivable','payable','asset','contra_asset','liability','equity','income','contra_income','cogs','expense'):raise HTTPException(400,'Tipe akun tidak valid')
  return {'type':typ}
 if kind in ('customer','supplier'):
  return {'phone':(f.get('phone') or '').strip()[:50], 'address':(f.get('address') or '').strip()[:500], 'contact_name':(f.get('contact_name') or '').strip()[:180], 'email':(f.get('email') or '').strip()[:180]}
 if kind=='item':
  typ=f.get('item_type') or 'goods'
  if typ not in ('goods','service'):raise HTTPException(400,'Jenis barang tidak valid')
  data={'type':typ}
  allowed={'inventory_account':('asset',),'cogs_account':('cogs',),'income_account':('income',),'expense_account':('expense',)}
  for key,types in allowed.items():
   code=(f.get(key) or '').strip()
   if code:account_for(req.state.db,req.state.company_id,code,types);data[key]=code
  try:price=dec(f.get('sale_price') or 0)
  except Exception:raise HTTPException(400,'Harga jual tidak valid')
  if price<0:raise HTTPException(400,'Harga jual tidak boleh negatif')
  data['sale_price']=str(price)
  unit=(f.get('unit') or '').strip()
  if unit and not req.state.db.query(Master).filter_by(company_id=req.state.company_id,kind='unit',code=unit).first():raise HTTPException(400,'Satuan belum terdaftar')
  data['unit']=unit
  return data
 if kind=='asset':
  raise HTTPException(404,'Modul aset tetap dinonaktifkan')
  cost=dec(f.get('asset_cost'));residual=dec(f.get('asset_residual'))
  months=int(f.get('asset_months') or 0)
  if months<1 or cost<residual:raise HTTPException(400,'Data aset tidak valid')
  return {'cost':str(cost),'residual':str(residual),'months':months,'start':f.get('asset_start') or date.today().strftime('%Y-%m')}
 return {}

@app.post('/masters/{kind}')
async def master_add(req:Request,kind:str,code:str=Form(...),name:str=Form(...),extra:str=Form('{}'),s=Depends(db)):
 u=user(req,s)
 if kind not in MASTER_KINDS:raise HTTPException(404)
 authorize(s,u,'create','masters/'+kind)
 lock_company_ledger(s,u.company_id)
 req.state.db=s;req.state.company_id=u.company_id
 data=await master_extra(req,kind)
 if s.query(Master).filter_by(company_id=u.company_id,kind=kind,code=code.strip()).first():raise HTTPException(400,'Kode sudah dipakai')
 enforce_master_limit(s,u.company_id,kind)
 x=Master(company_id=u.company_id,kind=kind,code=code.strip()[:60],name=name.strip()[:180],extra=json.dumps(data));s.add(x);s.flush()
 f=await req.form()
 if kind in ('coa','customer','supplier','item') and (dec(f.get('opening_balance') or 0) or quantity_value(f.get('opening_qty') or 0)):
  opening_balance(s,u,x,dec(f.get('opening_balance') or 0),quantity_value(f.get('opening_qty') or 0),dec(f.get('opening_unit_cost') or 0),int(f.get('opening_warehouse') or 0))
 audit(s,u,'create',kind,x.id,x.code);s.commit();return go('/masters/'+kind)
@app.post('/masters/{kind}/{mid}/edit')
async def master_edit(req:Request,kind:str,mid:int,code:str=Form(...),name:str=Form(...),extra:str=Form('{}'),s=Depends(db)):
 u=user(req,s);authorize(s,u,'edit','masters/'+kind);lock_company_ledger(s,u.company_id);x=master(s,u.company_id,kind,mid)
 req.state.db=s;req.state.company_id=u.company_id
 data=await master_extra(req,kind)
 if s.query(Master).filter(Master.company_id==u.company_id,Master.kind==kind,Master.code==code.strip(),Master.id!=mid).first():
  raise HTTPException(400,'Kode sudah digunakan master lain')
 if kind=='coa':
  old=json.loads(x.extra or '{}')
  system=old.get('system_code') or (x.code if x.code in SYSTEM_CODES else None)
  if system:
   data['system_code']=system
   # Account classification drives financial reports: do not silently change system account class.
   data['type']=SYSTEM_CODES[system][1]
  if data.get('type')!='bank' and s.query(BankStatementBatch.id).filter_by(company_id=u.company_id,account_id=mid).first():raise HTTPException(400,'Tipe akun bank tidak dapat diubah selama rekening koran masih tersimpan')
 x.code=code.strip()[:60];x.name=name.strip()[:180];x.extra=json.dumps(data)
 f=await req.form()
 if kind in ('coa','customer','supplier','item') and ('opening_balance' in f or (kind=='item' and 'opening_qty' in f)):
  opening_balance(s,u,x,dec(f.get('opening_balance') or 0),quantity_value(f.get('opening_qty') or 0),dec(f.get('opening_unit_cost') or 0),int(f.get('opening_warehouse') or 0))
 audit(s,u,'edit',kind,x.id,x.code);s.commit();return go('/masters/'+kind)
@app.post('/masters/{kind}/{mid}/delete')
def master_delete(req:Request,kind:str,mid:int,s=Depends(db)):
 u=user(req,s);authorize(s,u,'delete','masters/'+kind);lock_company_ledger(s,u.company_id);x=master(s,u.company_id,kind,mid)
 if kind=='coa' and s.query(BankStatementBatch.id).filter_by(company_id=u.company_id,account_id=mid).first():raise HTTPException(400,'Akun bank memiliki rekening koran yang diimpor')
 if kind=='coa' and (system_code(x) in SYSTEM_CODES or s.query(Journal).filter_by(company_id=u.company_id,account_id=mid).first()):raise HTTPException(400,'Akun sistem atau akun terpakai tidak bisa dihapus')
 if kind=='warehouse' and s.query(Stock).filter_by(company_id=u.company_id,warehouse_id=mid).first():raise HTTPException(400,'Gudang sudah memiliki mutasi')
 if kind=='item' and s.query(Stock).filter_by(company_id=u.company_id,item_id=mid).first():raise HTTPException(400,'Barang sudah memiliki mutasi')
 if s.query(Document).filter_by(company_id=u.company_id,party_id=mid).first():raise HTTPException(400,'Master digunakan dokumen')
 audit(s,u,'delete',kind,x.id,x.code);s.delete(x);s.commit();return go('/masters/'+kind)
@app.get('/subledger')
def subledger(req:Request,account_id:int=0,party_id:int=0,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','subledger')
 accounts=[a for a in s.query(Master).filter_by(company_id=u.company_id,kind='coa').all() if account_type(a) in ('receivable','payable')]
 parties=s.query(Master).filter(Master.company_id==u.company_id,Master.kind.in_(['customer','supplier'])).order_by(Master.name).all()
 rows=[];balance=ZERO
 if account_id:
  a=master(s,u.company_id,'coa',account_id)
  if account_type(a) not in ('receivable','payable'):raise HTTPException(400,'Pilih akun piutang/hutang')
  q=s.query(Journal,JournalParty).join(JournalParty,JournalParty.journal_id==Journal.id).filter(Journal.company_id==u.company_id,Journal.account_id==account_id)
  if party_id:master(s,u.company_id,'customer' if account_type(a)=='receivable' else 'supplier',party_id);q=q.filter(JournalParty.party_id==party_id)
  for j,jp in q.order_by(Journal.date,Journal.id).all():
   balance+=dec(j.debit)-dec(j.credit)
   rows.append({'date':j.date,'debit':j.debit,'credit':j.credit,'balance':balance,'party_id':jp.party_id,'doc_id':j.doc_id})
 docs={x.id:x.number for x in s.query(Document).filter_by(company_id=u.company_id).all()}
 names={x.id:x.name for x in parties}
 return page(req,s,'Buku Besar Pembantu',subledger_accounts=accounts,subledger_parties=parties,subledger_rows=rows,subledger_names=names,subledger_docs=docs,selected_account=account_id,selected_party=party_id)
@app.get('/settings/plan')
def plan_page(req:Request,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','settings/plan')
 return page(req,s,'Informasi Paket & Versi',plan_info=True)

# Billing invoices use signed-session CSRF tokens and a company lock before
# every state transition. Existing accounting documents are never affected.
def billing_token(req):
 if not req.session.get('billing_csrf'):req.session['billing_csrf']=secrets.token_urlsafe(32)
 return req.session['billing_csrf']
def billing_csrf(req,token):
 expected=req.session.get('billing_csrf','')
 if not expected or not hmac.compare_digest(str(expected).encode(),str(token or '').encode()):
  raise HTTPException(403,'Form tidak valid atau sesi berubah. Muat ulang halaman.')
def billing_config(s):
 cfg=s.get(BillingSettings,1)
 return {key:getattr(cfg,key) if cfg else val for key,val in bill.BANK_DEFAULT.items()}
def billing_owner(req,s):
 u=user(req,s);authorize(s,u,'view','settings/upgrade');owner_required(s,u);return u
def invoice_owned(s,bid,cid,locked=False):
 q=s.query(BillingInvoice).filter_by(id=bid,company_id=cid)
 if locked:q=q.populate_existing().with_for_update()
 order=q.first()
 if not order:raise HTTPException(404,'Invoice tidak ditemukan')
 return order
def open_invoice(s,cid):
 return s.query(BillingInvoice).filter(BillingInvoice.company_id==cid,BillingInvoice.status.in_(bill.OPEN_STATUSES)).order_by(BillingInvoice.id.desc()).first()
def billing_link(order):
 return '/settings/upgrade?invoice='+str(order.id)
def billing_admin_link(order):
 return '/platform-admin/billing/'+str(order.id)
def billing_message(req,msg):
 req.session['billing_notice']=msg
def billing_proofs(s,bid):
 return s.query(BillingProof).filter_by(invoice_id=bid).order_by(BillingProof.id.desc()).all()
def invoice_messages(s,bid):
 return s.query(BillingEmail).filter_by(invoice_id=bid).order_by(BillingEmail.id.desc()).all()
def billing_url(path):
 # Fixed canonical app origin; never use the request Host to generate email links.
 return 'https://app.aciscounting.id'+path
def queue_billing_email(s,order,kind,recipient,subject,body):
 e=BillingEmail(invoice_id=order.id,kind=kind,recipient=recipient,subject=subject,body=body,status='queued')
 s.add(e);s.flush();return e.id
def deliver_billing_email(s,eid):
 # Financial state is already committed. Email failure never reverses approvals.
 e=s.get(BillingEmail,eid)
 if not e or e.status=='sent':return
 attachment=None
 try:
  order=s.get(BillingInvoice,e.invoice_id)
  if bill.email_enabled() and e.kind=='invoice':
   attachment=(order.number+'.pdf',bill.invoice_pdf(order))
  status=bill.send_email(e.recipient,e.subject,e.body,attachment,'billing-'+order.number+'-'+str(e.id))
 except Exception:status='failed'
 try:
  e.status=status;e.sent_at=datetime.utcnow() if status=='sent' else None;s.commit()
 except Exception:s.rollback()
def billing_view(req,s,u,invoice=0):
 is_owner=role_of(s,u)=='owner'
 active=open_invoice(s,u.company_id) if is_owner else None
 order=invoice_owned(s,invoice,u.company_id) if invoice and is_owner else active
 if invoice and not is_owner:raise HTTPException(403,'Invoice hanya dapat dilihat Owner')
 history=s.query(BillingInvoice).filter_by(company_id=u.company_id).order_by(BillingInvoice.id.desc()).limit(50).all() if is_owner else []
 proofs=billing_proofs(s,order.id) if order else []
 # Expose only statuses of the user's invoice email, not internal admin notices.
 email_status=next((x.status for x in invoice_messages(s,order.id) if x.kind=='invoice'),None) if order else None
 ctx=dict(upgrade_info=True,billing_is_owner=is_owner,billing_order=order,billing_active=active,billing_history=history,
          billing_proofs=proofs,billing_status_labels=bill.STATUS_LABELS,billing_token=billing_token(req),
          billing_notice=req.session.pop('billing_notice',''),billing_bank=billing_config(s),billing_money=bill.money,
          billing_time=bill.local_time,billing_activation_text=bill.ACTIVATION_TEXT,billing_email_enabled=bill.email_enabled(),billing_email_status=email_status,billing_plans=bill.PLANS,billing_plan=bill.invoice_plan)
 response=page(req,s,'Upgrade ke PRO',**ctx);response.headers['Cache-Control']='private, no-store';return response

@app.get('/settings/upgrade')
def upgrade_page(req:Request,invoice:int=0,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','settings/upgrade');return billing_view(req,s,u,invoice)

@app.post('/settings/upgrade/create')
def billing_create(req:Request,csrf:str=Form(...),company_name:str=Form(...),pic_name:str=Form(...),whatsapp:str=Form(...),billing_cycle:str=Form('annual'),s=Depends(db)):
 u=billing_owner(req,s);billing_csrf(req,csrf)
 try:selected=bill.plan_info(billing_cycle)
 except ValueError as e:raise HTTPException(400,str(e))
 lock_company_ledger(s,u.company_id)
 active=open_invoice(s,u.company_id)
 if active:
  if active.billing_cycle!=billing_cycle:billing_message(req,'Masih ada invoice '+bill.invoice_plan(active)['name']+' yang aktif. Selesaikan atau batalkan invoice belum dibayar sebelum memilih paket lain.')
  return go(billing_link(active))
 try:
  company_name=bill.required_text(company_name,'Nama perusahaan / PT',180)
  pic_name=bill.required_text(pic_name,'Nama PIC',120);phone=bill.whatsapp(whatsapp);email=bill.email_address(u.email)
 except ValueError as e:raise HTTPException(400,str(e))
 if s.query(func.count(BillingInvoice.id)).filter(BillingInvoice.company_id==u.company_id,BillingInvoice.created_at>=datetime.utcnow()-timedelta(days=1)).scalar()>=3:
  raise HTTPException(429,'Maksimal tiga invoice baru per 24 jam. Silakan hubungi admin bila diperlukan.')
 cfg=billing_config(s)
 order=BillingInvoice(company_id=u.company_id,user_id=u.id,number=bill.billing_number(business_today()),company_name=company_name,pic_name=pic_name,whatsapp=phone,email=email,amount=selected['amount'],billing_cycle=billing_cycle,status='awaiting_payment',**cfg)
 s.add(order);s.flush()
 eid=queue_billing_email(s,order,'invoice',email,'Invoice '+selected['name']+' '+order.number,
  'Terima kasih. Invoice '+order.number+' untuk '+order.company_name+' · '+selected['name']+' ('+selected['period']+') senilai '+bill.money(order.amount)+'.\nTransfer ke '+order.bank_name+' '+order.bank_number+' a.n. '+order.bank_holder+'.\nUpload bukti: '+billing_url(billing_link(order))+'\n'+bill.ACTIVATION_TEXT)
 s.commit();deliver_billing_email(s,eid);billing_message(req,'Invoice berhasil diterbitkan. Unduh invoice dan upload bukti setelah transfer.')
 return go(billing_link(order))

@app.post('/settings/upgrade/{bid}/upload')
def billing_upload(req:Request,bid:int,csrf:str=Form(...),sender_name:str=Form(...),payment_date:str=Form(...),note:str=Form(''),receipt:UploadFile=File(...),s=Depends(db)):
 u=billing_owner(req,s);billing_csrf(req,csrf)
 try:
  sender=bill.required_text(sender_name,'Nama pengirim transfer',120)
  sent_date=transaction_date(payment_date)
  if sent_date>business_today().isoformat():raise ValueError('Tanggal pembayaran tidak boleh setelah hari ini.')
  note=str(note or '').strip()[:240]
  data=receipt.file.read(bill.PROOF_MAX+1);mime,ext,digest=bill.validate_proof(data)
 except ValueError as e:raise HTTPException(400,str(e))
 finally:receipt.file.close()
 lock_company_ledger(s,u.company_id);order=invoice_owned(s,bid,u.company_id,True)
 if order.status=='review':
  billing_message(req,'Bukti sudah diterima dan sedang menunggu verifikasi.');return go(billing_link(order))
 if order.status not in ('awaiting_payment','needs_revision'):raise HTTPException(409,'Invoice tidak menerima bukti pembayaran lagi.')
 if s.query(func.count(BillingProof.id)).filter_by(invoice_id=order.id).scalar()>=5:raise HTTPException(400,'Maksimal lima unggahan per invoice. Hubungi admin.')
 proof=BillingProof(invoice_id=order.id,sender_name=sender,payment_date=sent_date,note=note,mime=mime,extension=ext,sha256=digest,size=len(data),data=data)
 s.add(proof);order.status='review';order.submitted_at=datetime.utcnow();order.review_note='';s.flush()
 recipient=billing_config(s)['notify_email']
 eid=queue_billing_email(s,order,'proof',recipient,'Bukti pembayaran baru '+order.number,
  'Bukti pembayaran '+order.number+' · '+order.company_name+' · '+bill.invoice_plan(order)['name']+' · '+bill.money(order.amount)+' telah diterima.\nTinjau mutasi bank dan verifikasi: '+billing_url(billing_admin_link(order))+'\nBatas target verifikasi 1×24 jam setelah bukti diterima.')
 s.commit();deliver_billing_email(s,eid);billing_message(req,'Bukti pembayaran berhasil dikirim. Menunggu verifikasi administrator maksimal 1×24 jam setelah bukti diterima, jika pembayaran valid.')
 return go(billing_link(order))

@app.post('/settings/upgrade/{bid}/cancel')
def billing_cancel(req:Request,bid:int,csrf:str=Form(...),s=Depends(db)):
 u=billing_owner(req,s);billing_csrf(req,csrf);lock_company_ledger(s,u.company_id);order=invoice_owned(s,bid,u.company_id,True)
 if order.status=='cancelled':return go(billing_link(order))
 # A paid/pending-review invoice is never silently cancelled by a click.
 if order.status!='awaiting_payment':raise HTTPException(409,'Invoice tidak dapat dibatalkan sendiri setelah bukti dikirim. Hubungi admin.')
 order.status='cancelled';order.reviewed_at=datetime.utcnow();order.review_note='Dibatalkan oleh pelanggan sebelum upload bukti.'
 s.commit();billing_message(req,'Invoice dibatalkan. Jangan lakukan transfer untuk invoice ini.');return go(billing_link(order))

@app.get('/settings/upgrade/{bid}/invoice.pdf')
def billing_invoice_download(req:Request,bid:int,s=Depends(db)):
 u=billing_owner(req,s);order=invoice_owned(s,bid,u.company_id)
 return Response(bill.invoice_pdf(order),media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="{order.number}.pdf"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

def proof_response(s,order,pid):
 p=s.query(BillingProof).filter_by(id=pid,invoice_id=order.id).first()
 if not p:raise HTTPException(404,'Bukti pembayaran tidak ditemukan')
 # Proof is a private DB BLOB. No static/public path or inline execution.
 return Response(p.data,media_type='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="{order.number}-bukti-{p.id}.{p.extension}"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

@app.get('/settings/upgrade/{bid}/proof/{pid}')
def billing_customer_proof(req:Request,bid:int,pid:int,s=Depends(db)):
 u=billing_owner(req,s);order=invoice_owned(s,bid,u.company_id);return proof_response(s,order,pid)


@app.get('/settings/cutoff')
def cutoff_settings(req:Request,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','settings/cutoff')
 return page(req,s,'Tanggal Mulai Pakai',cutoff_settings=True,cutoff_saved=req.session.pop('cutoff_saved',False))
@app.post('/settings/cutoff')
async def save_cutoff(req:Request,s=Depends(db)):
 u=user(req,s);authorize(s,u,'edit','settings/cutoff');f=await req.form();lock_company_ledger(s,u.company_id)
 value=transaction_date(f.get('cutoff_date'))
 c=s.get(Company,u.company_id)
 previous=c.cutoff_date or 'belum diatur'
 c.cutoff_date=value;audit(s,u,'update','cutoff',c.id,previous+' → '+value);s.commit();req.session['cutoff_saved']=True;return go('/settings/cutoff')

@app.get('/print-design')
def print_design(req:Request,s=Depends(db)):
 u=user(req,s)
 authorize(s,u,'view','print-design')
 if not is_pro(s,u.company_id):raise HTTPException(403,'Desain cetakan khusus tersedia di PRO')
 templates={x.kind:x for x in s.query(PrintTemplate).filter_by(company_id=u.company_id).all()}
 return page(req,s,'Desain Cetakan',print_templates=templates)
@app.post('/print-design')
async def save_print_design(req:Request,s=Depends(db)):
 u=user(req,s);authorize(s,u,'edit','print-design')
 if not is_pro(s,u.company_id):raise HTTPException(403,'Desain cetakan khusus tersedia di PRO')
 f=await req.form()
 kind=str(f.get('kind') or 'invoice');paper=str(f.get('paper') or 'A4')
 if kind not in ('invoice','delivery') or paper not in ('A4','A5','Letter'):raise HTTPException(400,'Format tidak valid')
 x=s.query(PrintTemplate).filter_by(company_id=u.company_id,kind=kind).first()
 if not x:x=PrintTemplate(company_id=u.company_id,kind=kind);s.add(x)
 x.paper=paper;x.title=str(f.get('title') or '')[:100];x.footer=str(f.get('footer') or '')[:300]
 fields=('show_logo','show_company','show_title','show_number','show_date','show_customer','show_address','show_sku','show_unit','show_qty','show_price','show_discount','show_tax','show_total','show_signature','show_footer')
 x.settings=json.dumps({key:key in f for key in fields}|{'accent':str(f.get('accent') or '#16845b')[:7],'extra_header':str(f.get('extra_header') or '')[:180],'extra_footer':str(f.get('extra_footer') or '')[:180]})
 logo=f.get('logo')
 if logo and getattr(logo,'filename',''):
  raw=await logo.read()
  if len(raw)>250000:raise HTTPException(400,'Logo maksimal 250 KB')
  if not (raw.startswith(b'\x89PNG\r\n\x1a\n') or raw.startswith(b'\xff\xd8\xff')):raise HTTPException(400,'Logo harus PNG/JPEG')
  x.logo=base64.b64encode(raw).decode()
 audit(s,u,'edit','print_template',0,kind);s.commit();return go('/print-design')
@app.get('/print-design/preview/{kind}')
def print_preview(req:Request,kind:str,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','print-design')
 if not is_pro(s,u.company_id):raise HTTPException(403,'Desain cetakan khusus tersedia di PRO')
 if kind not in ('invoice','delivery'):raise HTTPException(404)
 t=s.query(PrintTemplate).filter_by(company_id=u.company_id,kind=kind).first()
 cfg=json.loads(t.settings or '{}') if t else {}
 def show(key):return cfg.get(key,True)
 company=s.get(Company,u.company_id).name
 parts=['<html lang="id"><meta charset="utf-8"><title>Pratinjau Cetakan</title><style>body{font:14px Arial;max-width:760px;margin:35px auto;padding:35px;border:1px solid #ddd;color:#223}h1{color:'+escape(cfg.get('accent','#16845b'))+'}table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #ddd;padding:10px;text-align:left}</style>']
 if show('show_company'):parts.append('<h2>'+escape(company)+'</h2>')
 if show('show_title'):parts.append('<h1>'+escape(t.title if t and t.title else ('FAKTUR PENJUALAN' if kind=='invoice' else 'SURAT JALAN'))+'</h1>')
 if cfg.get('extra_header'):parts.append('<p>'+escape(cfg['extra_header'])+'</p>')
 if show('show_number'):parts.append('<p>Nomor: CONTOH-001</p>')
 if show('show_date'):parts.append('<p>Tanggal: '+date.today().isoformat()+'</p>')
 if show('show_customer'):parts.append('<p>Pelanggan: Contoh Pelanggan</p>')
 cols=['Barang'];cols+=['Kode'] if show('show_sku') else [];cols+=['Qty'] if show('show_qty') else [];cols+=['Satuan'] if show('show_unit') else []
 if kind=='invoice':cols+=['Harga'] if show('show_price') else [];cols+=['Diskon'] if show('show_discount') else []
 parts.append('<table><tr>'+''.join('<th>'+x+'</th>' for x in cols)+'</tr><tr>'+''.join('<td>'+x+'</td>' for x in ['Contoh Produk']+(['BRG-001'] if show('show_sku') else [])+(['2'] if show('show_qty') else [])+(['pcs'] if show('show_unit') else [])+(['100.000'] if kind=='invoice' and show('show_price') else [])+(['0'] if kind=='invoice' and show('show_discount') else []))+'</tr></table>')
 if kind=='invoice' and show('show_total'):parts.append('<p style="text-align:right">Total: Rp200.000</p>')
 if show('show_signature'):parts.append('<p style="margin-top:55px">Penerima: ______________ &nbsp;&nbsp; Petugas: ______________</p>')
 if show('show_footer') and t and t.footer:parts.append('<p>'+escape(t.footer)+'</p>')
 if cfg.get('extra_footer'):parts.append('<p>'+escape(cfg['extra_footer'])+'</p>')
 parts.append('<p style="color:#888;font-size:11px">Pratinjau data contoh, bukan dokumen transaksi asli.</p></html>')
 return HTMLResponse(''.join(parts))
@app.get('/audit-trail')
def audit_trail(req:Request,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','audit-trail')
 records=s.query(Activity).filter_by(company_id=u.company_id).order_by(Activity.id.desc()).limit(500).all()
 people={x.id:x.name for x in s.query(User).filter_by(company_id=u.company_id).all()}
 return page(req,s,'Audit Trail',audit_records=records,audit_people=people)
@app.get('/access')
def access_page(req:Request,role:str='admin',s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','access')
 if role not in ROLES:raise HTTPException(400,'Role tidak valid')
 members=s.query(User).filter_by(company_id=u.company_id).all()
 roles={r.user_id:r.role for r in s.query(MemberRole).filter_by(company_id=u.company_id).all()}
 rules={(r.module,r.action):r.allowed for r in s.query(RoleRule).filter_by(company_id=u.company_id,role=role).all()}
 return page(req,s,'Hak Akses',members=members,member_roles=roles,role_modules=MODULES,role_actions=ACTIONS,
  role_rules=role_matrix(role,rules),role_labels=ROLES,selected_role=role,permissions_saved=req.session.pop('permissions_saved',False))
@app.post('/access/add')
def access_add(req:Request,name:str=Form(...),email:str=Form(...),password:str=Form(...),role:str=Form('viewer'),s=Depends(db)):
 u=user(req,s);owner_required(s,u);lock_company_ledger(s,u.company_id)
 if not is_pro(s,u.company_id):raise HTTPException(403,'Multi-user hanya tersedia di PRO')
 if s.query(func.count(User.id)).filter_by(company_id=u.company_id).scalar()>=PRO_USER_LIMIT:raise HTTPException(403,f'Batas PRO {PRO_USER_LIMIT} pengguna')
 if role not in ('admin','accounting','sales','purchasing','viewer'):raise HTTPException(400,'Peran tidak valid')
 if len(password)<10:raise HTTPException(400,'Password minimal 10 karakter')
 if s.query(User).filter_by(email=email.strip().lower()).first():raise HTTPException(400,'Email sudah terdaftar')
 x=User(company_id=u.company_id,name=name[:120],email=email.strip().lower(),password=ph.hash(password));s.add(x);s.flush()
 usage(s,x,'register');s.add(MemberRole(company_id=u.company_id,user_id=x.id,role=role));audit(s,u,'create','user',x.id,email);s.commit();return go('/access')
@app.post('/access/rules')
async def access_rules(req:Request,s=Depends(db)):
 u=user(req,s);owner_required(s,u);f=await req.form()
 role=str(f.get('role') or '')
 if role not in ROLES:raise HTTPException(400,'Role tidak valid')
 if f.get('rules_version')!=APP_VERSION:raise HTTPException(400,'Form hak akses sudah berubah. Muat ulang halaman terlebih dahulu.')
 existing={(r.module,r.action):r for r in s.query(RoleRule).filter_by(company_id=u.company_id,role=role).all()}
 for (module,action),allowed in matrix_from_form(f).items():
  rule=existing.get((module,action))
  if not rule:rule=RoleRule(company_id=u.company_id,role=role,module=module,action=action);s.add(rule)
  rule.allowed=allowed
 audit(s,u,'edit','role_rules',0,role);s.commit();req.session['permissions_saved']=True
 return go('/access?role='+role)
@app.post('/access/{uid}/role')
def access_role(req:Request,uid:int,role:str=Form(...),s=Depends(db)):
 u=user(req,s);owner_required(s,u)
 if uid==u.id:raise HTTPException(400,'Tidak dapat mengubah peran sendiri')
 if role not in ('admin','accounting','sales','purchasing','viewer'):raise HTTPException(400,'Peran tidak valid')
 member=owned(s,User,uid,u.company_id);r=s.query(MemberRole).filter_by(user_id=uid,company_id=u.company_id).first()
 if not r:raise HTTPException(400,'Pemilik akun tidak dapat diturunkan dari sini')
 r.role=role;audit(s,u,'role_change','user',uid,role);s.commit();return go('/access')
@app.get('/transactions')
def transactions_overview(req:Request,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','transactions')
 role,stored=role_permissions(s,u)
 visible={k:v for k,v in KINDS.items() if is_allowed(role,stored,doc_module(k))}
 kinds=list(visible)
 if role=='owner':kinds.append('opening')
 docs=s.query(Document).filter(Document.company_id==u.company_id,Document.kind.in_(kinds)).order_by(Document.date.desc(),Document.id.desc()).limit(500).all()
 return page(req,s,'Semua Transaksi',transaction_overview=docs,transaction_names=visible)

@app.get('/documents/{kind}')
def documents(req:Request,kind:str,view:str='',s=Depends(db)):
 u=user(req,s);authorize(s,u,'view',doc_module(kind))
 if kind not in KINDS:raise HTTPException(404)
 if kind in ('transfer','adjust','sale_return','purchase_return') and not is_pro(s,u.company_id):raise HTTPException(403,'Menu ini hanya tersedia pada paket PRO. Buka Pengaturan → Upgrade ke PRO.')
 ensure_system_coas(s,u.company_id);s.commit()
 items=s.query(Document).filter(Document.company_id==u.company_id,Document.kind.in_(('cash_in','bank_in') if kind=='cash_in' else ('cash_out','bank_out') if kind=='cash_out' else (kind,))).order_by(Document.id.desc()).all()
 role,stored=role_permissions(s,u)
 writable=any(is_allowed(role,stored,doc_module(kind),action) for action in ('create','edit'))
 details={d.id:json.loads(d.payload or '{}') for d in items}
 # Only send lookup data needed by this module. A View-only role needs references
 # attached to its visible documents, not every unused item, party or account.
 needed={'coa'}
 if kind in ('sale','sale_return','purchase','purchase_return','transfer','adjust'):needed.update(('item','warehouse'))
 if kind.startswith('sale'):needed.add('customer')
 if kind.startswith('purchase'):needed.add('supplier')
 if kind=='sale':needed.add('salesman')
 if kind=='journal':needed.update(('customer','supplier'))
 lists={k:(s.query(Master).filter_by(company_id=u.company_id,kind=k).all() if k in needed else []) for k in ('customer','supplier','item','warehouse','coa','asset','salesman')}
 invoice_ids={int(details[d.id]['invoice_id']) for d in items if kind in ('sale_receipt','purchase_payment') and details[d.id].get('invoice_id')}
 if not writable:
  ids=set()
  codes=set()
  for d in items:
   p=details[d.id]
   ids.update((d.party_id,d.warehouse_id,p.get('item_id'),p.get('to_warehouse'),p.get('salesman_id')))
   for row in p.get('items',[]):ids.update((row.get('item_id'),row.get('warehouse_id')))
   for row in p.get('entries',[]):
    ids.add(row.get('party_id'));codes.add(row.get('account'))
   for row in p.get('counter_lines',[]):codes.add(row.get('account'))
   for field in ('control_account','cash_bank_account','bank','account','adjustment_account'):codes.add(p.get(field))
   if d.kind in ('sale_receipt','purchase_payment') and p.get('invoice_id'):invoice_ids.add(int(p['invoice_id']))
  # Legacy documents may omit default system accounts from the payload.
  codes.update(('1100','2000','1000','1010','4000','6000','1201'))
  for k in lists:
   if k=='coa':lists[k]=[m for m in lists[k] if m.code in codes or system_code(m) in codes]
   else:lists[k]=[m for m in lists[k] if m.id in ids or str(m.id) in ids]
 invoice_choices=[]
 if kind in ('sale_receipt','purchase_payment'):
  invoice_kind='sale' if kind=='sale_receipt' else 'purchase'
  q=s.query(Document).filter_by(company_id=u.company_id,kind=invoice_kind,status='posted')
  if not writable:q=q.filter(Document.id.in_(list(invoice_ids)))
  for inv in q.order_by(Document.date.desc(),Document.id.desc()).all():
   balance=invoice_outstanding(s,u.company_id,inv)
   if balance>0 or inv.id in invoice_ids:
    code=json.loads(inv.payload or '{}').get('control_account') or ('1100' if kind=='sale_receipt' else '2000')
    control=account_for(s,u.company_id,code).code
    invoice_choices.append({'id':inv.id,'party_id':inv.party_id,'number':inv.number,'remaining':balance,'control':control})
 return page(req,s,KINDS[kind],kind=kind,items=items,lists=lists,invoice_choices=invoice_choices,kind_label=KINDS[kind],list_only=(view=='list'),invoice_sources=s.query(Document).filter_by(company_id=u.company_id,kind=('sale' if kind=='sale_return' else 'purchase'),status='posted').all() if writable and kind in ('sale_return','purchase_return') else [],doc_details=details,imported_count=req.query_params.get('imported',''),transaction_saved=req.session.pop('transaction_saved',None))
def unique_document_number(s,cid,number,exclude_id=None):
 number=str(number or '').strip()
 if not number or len(number)>60:raise HTTPException(400,'Nomor dokumen wajib diisi, maksimal 60 karakter')
 if number.upper().startswith('OPEN-'):raise HTTPException(400,'Awalan OPEN- khusus saldo awal sistem')
 q=s.query(Document.id).filter_by(company_id=cid,number=number)
 if exclude_id:q=q.filter(Document.id!=exclude_id)
 if q.first():raise HTTPException(409,f'Nomor dokumen {number} sudah digunakan. Gunakan nomor lain.')
 return number

LINE_KINDS=('sale','purchase','sale_return','purchase_return')
async def form_payload(req,s,cid,kind,warehouse_id=0):
 form=await req.form()
 if kind in LINE_KINDS:
  ids=form.getlist('item_id[]');qtys=form.getlist('qty[]');prices=form.getlist('price[]');rates=form.getlist('tax_rate[]');discounts=form.getlist('discount[]') or ['0']*len(ids)
  warehouses=form.getlist('line_warehouse_id[]') or ['0']*len(ids)
  if not (len(ids)==len(qtys)==len(prices)==len(rates)==len(discounts)==len(warehouses)):raise HTTPException(400,'Tabel barang tidak lengkap')
  rows=[]
  for iid,qty,price,rate,discount,wh in zip(ids,qtys,prices,rates,discounts,warehouses):
   if not iid:raise HTTPException(400,'Pilih barang/jasa pada setiap baris')
   item=master(s,cid,'item',form_id(iid))
   w=form_id(wh) or form_id(warehouse_id)
   if w:master(s,cid,'warehouse',w)
   if json.loads(item.extra or '{}').get('type','goods')=='goods' and not w:raise HTTPException(400,'Pilih gudang pada baris barang: '+item.name)
   q=quantity_value(qty);pr=dec(price);rt=dec(rate);ds=dec(discount)
   if q<=0 or pr<0 or rt not in (ZERO,D('11'),D('12')) or ds<0 or ds>dec(q*pr):raise HTTPException(400,'Qty, harga, diskon atau PPN tidak valid: '+item.name)
   rows.append({'item_id':form_id(iid),'warehouse_id':w,'qty':str(q),'price':str(pr),'tax_rate':str(rt),'discount':str(ds)})
  if not rows:raise HTTPException(400,'Tambahkan minimal satu barang/jasa')
  seen=set()
  for row in rows:
   item=master(s,cid,'item',row['item_id'])
   key=(item.id,row['warehouse_id'] if json.loads(item.extra or '{}').get('type','goods')=='goods' else 0)
   if key in seen:raise HTTPException(400,'Barang yang sama pada gudang yang sama cukup satu baris')
   seen.add(key)
  inv_discount=dec(form.get('invoice_discount'))
  if inv_discount<0 or inv_discount>sum((dec(D(z['qty'])*D(z['price']))-D(z['discount']) for z in rows),ZERO):raise HTTPException(400,'Diskon faktur tidak valid')
  p={'items':rows,'control_account':(form.get('control_account') or ('1100' if kind.startswith('sale') else '2000')),'invoice_discount':str(inv_discount),'due_date':transaction_date(form.get('due_date')) if form.get('due_date') else '','salesman_id':form_id(form.get('salesman_id')) if kind=='sale' else 0,'pay_cash':bool(form.get('pay_cash')),'cash_bank_account':str(form.get('cash_bank_account') or '')}
  p['control_account']=account_for(s,cid,p['control_account'],('receivable',) if kind.startswith('sale') else ('payable',)).code
  if kind in ('sale','purchase') and p['pay_cash']:account_for(s,cid,p['cash_bank_account'],('cash','bank'))
  if kind=='sale' and p['salesman_id']:master(s,cid,'salesman',p['salesman_id'])
  if kind.endswith('return'):p['source_id']=form_id(form.get('source_id'))
  return p
 if kind=='journal':
  entries=[]
  codes=form.getlist('account[]');debits=form.getlist('debit[]');credits=form.getlist('credit[]');parties=form.getlist('line_party_id[]') or ['0']*len(codes)
  if not (len(codes)==len(debits)==len(credits)==len(parties)):raise HTTPException(400,'Rincian jurnal tidak lengkap')
  for code,dr,cr,party in zip(codes,debits,credits,parties):
   dr,cr=dec(dr),dec(cr)
   if not code:
    if dr or cr:raise HTTPException(400,'Pilih akun pada baris jurnal')
    continue
   if dr<0 or cr<0 or (dr and cr):raise HTTPException(400,'Isi debit atau kredit saja dan gunakan nominal positif')
   a=account_for(s,cid,code)
   party=form_id(party)
   if account_type(a) in ('receivable','payable'):
    if not party:raise HTTPException(400,'Akun Piutang/Hutang harus memilih pelanggan/pemasok')
    master(s,cid,'customer' if account_type(a)=='receivable' else 'supplier',party)
   else:party=0
   entries.append({'account':a.code,'debit':str(dr),'credit':str(cr),'party_id':party})
  if not entries:raise HTTPException(400,'Tambahkan minimal satu akun jurnal')
  return {'entries':entries}
 if kind in ('transfer','adjust'):
  return {'item_id':form_id(form.get('single_item_id')),'qty':str(quantity_value(form.get('single_qty'))),'amount':str(dec(form.get('single_amount'))),'to_warehouse':form_id(form.get('to_warehouse')),'adjustment_account':str(form.get('adjustment_account') or '1201')}
 if kind in ('cash_in','cash_out','bank_in','bank_out'):
  codes=form.getlist('counter_account[]');amounts=form.getlist('counter_amount[]')
  if len(codes)!=len(amounts):raise HTTPException(400,'Baris akun lawan tidak lengkap')
  if not codes or len(codes)>100:raise HTTPException(400,'Isi 1–100 baris akun lawan')
  lines=[]
  for code,value in zip(codes,amounts):
   a=account_for(s,cid,code);n=dec(value)
   if account_type(a) in ('cash','bank','receivable','payable') or n<=0:raise HTTPException(400,'Akun lawan atau nominal tidak valid')
   lines.append({'account':a.code,'amount':str(n)})
  total=dec(sum((dec(z['amount']) for z in lines),ZERO))
  return {'amount':str(total),'cash_bank_account':account_for(s,cid,form.get('cash_bank_account') or '1000',('cash','bank')).code,'counter_lines':lines}
 amount=dec(form.get('amount'));invoice_id=form_id(form.get('invoice_id'))
 if amount<=0:raise HTTPException(400,'Nominal pembayaran harus positif')
 if not invoice_id:raise HTTPException(400,'Pilih faktur outstanding untuk alokasi pembayaran')
 inv=owned(s,Document,invoice_id,cid)
 expected='sale' if kind=='sale_receipt' else 'purchase'
 if inv.kind!=expected or inv.status!='posted' or inv.party_id!=form_id(form.get('party_id')):raise HTTPException(400,'Pilih faktur sesuai pelanggan/pemasok')
 control_type=('receivable',) if expected=='sale' else ('payable',)
 default='1100' if expected=='sale' else '2000'
 control=account_for(s,cid,form.get('control_account') or default,control_type)
 inv_account=account_for(s,cid,json.loads(inv.payload or '{}').get('control_account') or default,control_type)
 if control.id!=inv_account.id:raise HTTPException(400,'Akun piutang/hutang harus sama dengan akun faktur')
 if amount>invoice_outstanding(s,cid,inv):raise HTTPException(400,'Nominal melebihi sisa faktur')
 return {'amount':str(amount),'bank':account_for(s,cid,form.get('bank') or '1010',('cash','bank')).code,'control_account':control.code,'invoice_id':invoice_id}

@app.post('/documents/{kind}')
async def document_add(req:Request,kind:str,number:str=Form(...),date_value:str=Form(...,alias='date'),party_id:int=Form(0),warehouse_id:int=Form(0),memo:str=Form(''),payload:str=Form('{}'),s=Depends(db)):
 u=user(req,s)
 if kind not in KINDS:raise HTTPException(404)
 authorize(s,u,'create',doc_module(kind))
 lock_company_ledger(s,u.company_id)
 if kind in ('transfer','adjust','sale_return','purchase_return') and not is_pro(s,u.company_id):raise HTTPException(403,'Fitur persediaan/retur tersedia di PRO')
 number=unique_document_number(s,u.company_id,number)
 date_value=transaction_date(date_value)
 enforce_document_limit(s,u.company_id,kind,date_value)
 if kind in ('sale','purchase','sale_return','purchase_return','sale_receipt','purchase_payment') and not party_id:raise HTTPException(400,'Pilih pelanggan/pemasok')
 p=await form_payload(req,s,u.company_id,kind,warehouse_id)
 if party_id:master(s,u.company_id,'customer' if kind in ('sale','sale_receipt','sale_return') else 'supplier' if kind in ('purchase','purchase_payment','purchase_return') else 'customer',party_id)
 if warehouse_id:master(s,u.company_id,'warehouse',warehouse_id)
 try:
  doc=Document(company_id=u.company_id,kind=kind,number=number,date=date_value,party_id=party_id or None,warehouse_id=warehouse_id or None,memo=memo[:1000],payload=json.dumps(p))
  s.add(doc);s.flush();record_with_replay(s,u,doc)
  audit(s,u,'create','document',doc.id,doc.number)
  audit(s,u,'record','document',doc.id,doc.number)
  experience_event(s,u,'saved:'+page_module('/documents/'+kind),window=0)
  s.commit()
 except Exception:
  s.rollback();raise
 req.session['transaction_saved']='Transaksi '+number+' berhasil disimpan dan tercatat.'
 return go('/documents/'+kind)
STOCK_KINDS=('sale','purchase','sale_return','purchase_return','transfer','adjust')
INVOICE_KINDS=('sale','purchase')
def ledger_items(doc):
 p=json.loads(doc.payload or '{}')
 return {int(z.get('item_id') or 0) for z in p.get('items',[])} | ({int(p['item_id'])} if p.get('item_id') else set())

def check_unlocked(s,doc):
 c=s.get(Company,doc.company_id)
 if c.locked_through and doc.date<=c.locked_through:
  raise HTTPException(400,'Periode sudah dikunci; transaksi tidak dapat diubah')

def clear_document_effects(s,x):
 """Remove generated data in the current transaction only."""
 ids=[r.id for r in s.query(Journal.id).filter_by(company_id=x.company_id,doc_id=x.id)]
 if ids:s.query(JournalParty).filter(JournalParty.company_id==x.company_id,JournalParty.journal_id.in_(ids)).delete(synchronize_session=False)
 s.query(Journal).filter_by(company_id=x.company_id,doc_id=x.id).delete(synchronize_session=False)
 s.query(Stock).filter_by(company_id=x.company_id,doc_id=x.id).delete(synchronize_session=False)
 x.status='draft';s.flush()

def linked_documents(s,invoice):
 kinds=('sale_receipt','sale_return') if invoice.kind=='sale' else ('purchase_payment','purchase_return')
 return [d for d in s.query(Document).filter(Document.company_id==invoice.company_id,Document.status=='posted',Document.kind.in_(kinds))
         if int(json.loads(d.payload or '{}').get('invoice_id' if d.kind==kinds[0] else 'source_id') or 0)==invoice.id]

def check_invoice_links(s,invoice):
 """Retain payment/return documents, but never create inconsistent allocations."""
 p=json.loads(invoice.payload or '{}');total=dec(p.get('amount',0));allocated=ZERO
 default='1100' if invoice.kind=='sale' else '2000'
 account=account_for(s,invoice.company_id,p.get('control_account') or default).id
 for d in linked_documents(s,invoice):
  dp=json.loads(d.payload or '{}')
  if d.party_id!=invoice.party_id or d.date<invoice.date:
   raise HTTPException(400,'Faktur '+invoice.number+' tidak sesuai pelanggan/pemasok atau tanggal transaksi terkait. Periksa '+d.number+'.')
  if account_for(s,invoice.company_id,dp.get('control_account') or default).id!=account:
   raise HTTPException(400,'Akun piutang/hutang faktur tidak sama dengan transaksi '+d.number+'.')
  if p.get('pay_cash') and d.kind in ('sale_receipt','purchase_payment'):
   raise HTTPException(400,'Faktur '+invoice.number+' sudah memiliki pembayaran terpisah.')
  allocated+=dec(dp.get('amount',0))
 if allocated>total:
  raise HTTPException(400,'Nilai faktur '+invoice.number+' lebih kecil dari pembayaran dan retur yang sudah tercatat.')

def journal_profile(s,d):
 result={}
 for j in s.query(Journal).filter_by(company_id=d.company_id,doc_id=d.id):
  key=(j.account_id, 'dr' if j.debit else 'cr')
  result[key]=result.get(key,ZERO)+D(j.debit or j.credit or 0)
 return result

def stock_profile(s,d):
 # Warehouse and quantities of later documents cannot silently change during costing.
 return sorted((x.item_id,x.warehouse_id,D(x.qty)) for x in s.query(Stock).filter_by(company_id=d.company_id,doc_id=d.id))

def verify_replay_profile(s,d,before,after):
 """For old documents never silently replace unrelated ledger allocations with current master data."""
 if before==after:return
 if d.kind=='transfer':
  allowed=set()
 elif d.kind=='purchase':
  allowed=set()
 elif d.kind in ('sale','sale_return'):
  allowed={a.id for a in s.query(Master).filter_by(company_id=d.company_id,kind='coa') if account_type(a) in ('asset','cogs')}
 elif d.kind=='purchase_return':
  allowed={a.id for a in s.query(Master).filter_by(company_id=d.company_id,kind='coa') if (account_type(a)=='asset' and system_code(a)!='1150') or system_code(a)=='1201'}
 else:
  p=json.loads(d.payload or '{}')
  allowed={account_for(s,d.company_id,p.get('adjustment_account') or '1201').id}
  allowed.update(a.id for a in s.query(Master).filter_by(company_id=d.company_id,kind='coa') if account_type(a)=='asset')
 # The only permissible numerical changes are inventory-cost entries. Existing nonzero
 # cost allocations must keep their accounts (a new/vanishing zero-cost entry is allowed).
 if any(before.get(k,ZERO)!=after.get(k,ZERO) for k in set(before)|set(after) if k[0] not in allowed):
  raise HTTPException(400,'Perhitungan ulang '+d.number+' menemukan perubahan akun atau nominal selain HPP. Periksa COA master barang terlebih dahulu.')
 fixed_cost_accounts=allowed-{a.id for a in s.query(Master).filter_by(company_id=d.company_id,kind='coa') if d.kind=='purchase_return' and system_code(a)=='1201'}
 for side in ('dr','cr'):
  old={k[0] for k in before if k[0] in fixed_cost_accounts and k[1]==side}
  new={k[0] for k in after if k[0] in fixed_cost_accounts and k[1]==side}
  if old and new and old!=new:
   raise HTTPException(400,'Pemetaan COA persediaan/HPP '+d.number+' berubah. Periksa akun barang sebelum koreksi.')

def record_with_replay(s,u,doc,old_date=None,old_items=None,deleting=False):
 """Recalculate affected stock documents in chronological order, in one DB transaction.
 The caller already holds the company lock. Existing drafts are never included.
 """
 if doc.kind not in STOCK_KINDS:
  if not deleting:record_transaction(s,doc)
  return
 start=min(doc.date,old_date or doc.date)
 affected=set(old_items or ())|ledger_items(doc)
 affected.discard(0)
 replays=[];profiles={}
 candidates=s.query(Document).filter(Document.company_id==doc.company_id,Document.status=='posted',Document.kind.in_(STOCK_KINDS),Document.date>=start,Document.id!=doc.id).order_by(Document.date,Document.id).all()
 # Expand dependencies forward whenever a multi-item document shares an affected item.
 # Include related returns even when the original invoice contains only services.
 nodes=[ReplayNode(d.id,d.date,frozenset(ledger_items(d)),int(json.loads(d.payload or '{}').get('source_id') or 0) if d.kind.endswith('return') else 0) for d in candidates]
 selected=set(plan_replay(nodes,affected,doc.id))
 for candidate in candidates:
  if candidate.id in selected:
   check_unlocked(s,candidate)
   replays.append(candidate);profiles[candidate.id]=(journal_profile(s,candidate),stock_profile(s,candidate))
 for candidate in replays:clear_document_effects(s,candidate)
 sequence=sorted(replays+([] if deleting else [doc]),key=lambda d:(d.date,d.id))
 invoices=set()
 for current in sequence:
  try:
   record_transaction(s,current)
   if current.id in profiles:
    previous_journal,previous_stock=profiles[current.id]
    if previous_stock!=stock_profile(s,current):raise HTTPException(400,'Tipe barang atau konfigurasi gudang berubah; periksa data master.')
    verify_replay_profile(s,current,previous_journal,journal_profile(s,current))
    audit(s,u,'recalculate','document',current.id,current.number+' · koreksi '+doc.number)
   if current.kind in INVOICE_KINDS:invoices.add(current.id)
   elif current.kind.endswith('return'):
    invoices.add(int(json.loads(current.payload or '{}').get('source_id') or 0))
  except HTTPException as exc:
   raise HTTPException(exc.status_code,'Perhitungan ulang '+current.number+' gagal: '+str(exc.detail)+'. Perubahan dibatalkan.') from exc
 for invoice_id in invoices:
  invoice=owned(s,Document,invoice_id,doc.company_id)
  check_invoice_links(s,invoice)

@app.post('/documents/{kind}/{did}/reopen')
def legacy_reopen(req:Request,kind:str,did:int,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view',doc_module(kind))
 raise HTTPException(410,'Alur transaksi sudah berubah. Muat ulang daftar dan gunakan Edit; perubahan akan langsung tercatat.')

@app.post('/documents/{kind}/{did}/edit')
async def document_edit(req:Request,kind:str,did:int,number:str=Form(...),date_value:str=Form(...,alias='date'),party_id:int=Form(0),warehouse_id:int=Form(0),memo:str=Form(''),payload:str=Form('{}'),s=Depends(db)):
 u=user(req,s);authorize(s,u,'edit',doc_module(kind))
 lock_company_ledger(s,u.company_id)
 if kind in ('transfer','adjust','sale_return','purchase_return') and not is_pro(s,u.company_id):raise HTTPException(403,'Fitur ini hanya tersedia di PRO')
 x=owned(s,Document,did,u.company_id)
 if x.kind!=kind or x.status not in ('draft','posted'):raise HTTPException(400,'Dokumen tidak dapat diubah')
 number=unique_document_number(s,u.company_id,number,x.id)
 date_value=transaction_date(date_value)
 if date_value[:7]!=x.date[:7]:enforce_document_limit(s,u.company_id,kind,date_value,exclude_id=x.id)
 if kind in ('sale','purchase','sale_return','purchase_return','sale_receipt','purchase_payment') and not party_id:raise HTTPException(400,'Pilih pelanggan/pemasok')
 try:
  old_date=x.date;old_items=ledger_items(x)
  if x.status=='posted':
   check_unlocked(s,x)
   clear_document_effects(s,x)
  # Removing the old allocation before parsing payment fields lets fully-paid invoices be edited.
  p=await form_payload(req,s,u.company_id,kind,warehouse_id)
  if party_id:master(s,u.company_id,'customer' if kind in ('sale','sale_receipt','sale_return') else 'supplier' if kind in ('purchase','purchase_payment','purchase_return') else 'customer',party_id)
  if warehouse_id:master(s,u.company_id,'warehouse',warehouse_id)
  x.number=number;x.date=date_value;x.party_id=party_id or None;x.warehouse_id=warehouse_id or None;x.memo=memo[:1000];x.payload=json.dumps(p)
  record_with_replay(s,u,x,old_date,old_items)
  audit(s,u,'edit','document',x.id,x.number);audit(s,u,'record','document',x.id,x.number)
  s.commit()
 except Exception:
  s.rollback();raise
 req.session['transaction_saved']='Perubahan '+number+' berhasil disimpan. Jurnal, stok, dan HPP terkait telah diperbarui sesuai kebutuhan.'
 return go('/documents/'+kind+'?view=list#transaction-list')
@app.post('/documents/{kind}/{did}/delete')
def document_delete(req:Request,kind:str,did:int,s=Depends(db)):
 u=user(req,s);authorize(s,u,'delete',doc_module(kind))
 lock_company_ledger(s,u.company_id)
 if kind in ('transfer','adjust','sale_return','purchase_return') and not is_pro(s,u.company_id):raise HTTPException(403,'Fitur ini hanya tersedia di PRO')
 x=owned(s,Document,did,u.company_id)
 if x.kind!=kind:raise HTTPException(404)
 try:
  if x.status=='posted':
   check_unlocked(s,x)
   if x.kind in INVOICE_KINDS and linked_documents(s,x):raise HTTPException(400,'Faktur masih memiliki pembayaran atau retur. Hapus transaksi terkait terlebih dahulu.')
   clear_document_effects(s,x)
   record_with_replay(s,u,x,deleting=True)
  audit(s,u,'delete','document',x.id,x.number)
  s.delete(x);s.commit()
 except:s.rollback();raise
 role,stored=role_permissions(s,u)
 return go('/transactions' if is_allowed(role,stored,'transactions') else '/documents/'+kind+'?view=list')
@app.post('/documents/{kind}/{did}/post')
def legacy_post(req:Request,kind:str,did:int,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view',doc_module(kind))
 raise HTTPException(410,'Pencatatan sekarang otomatis saat menyimpan transaksi. Muat ulang daftar dan edit data lama bila perlu.')

@app.get('/documents/sale/{did}/print/{print_type}')
def print_sale(req:Request,did:int,print_type:str,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','documents/sale')
 if print_type not in ('invoice','delivery'):raise HTTPException(404,'Jenis cetakan tidak ditemukan')
 doc=owned(s,Document,did,u.company_id)
 if doc.kind!='sale' or doc.status!='posted':raise HTTPException(400,'Cetak hanya tersedia untuk faktur penjualan yang sudah tercatat')
 company=s.get(Company,u.company_id)
 party=master(s,u.company_id,'customer',doc.party_id) if doc.party_id else None
 payload=json.loads(doc.payload or '{}')
 template=s.query(PrintTemplate).filter_by(company_id=u.company_id,kind=print_type).first()
 paper={'A4':A4,'A5':A5,'Letter':letter}.get(template.paper if template else 'A4',A4)
 cfg=json.loads(template.settings or '{}') if template else {}
 def show(key):return cfg.get(key,True)
 output=io.BytesIO();pdf=Canvas(output,pagesize=paper)
 W,H=paper; margin=42;y=H-48
 def txt(x,y,value,size=10,bold=False):
  pdf.setFont('Helvetica-Bold' if bold else 'Helvetica',size)
  pdf.drawString(x,y,str(value).encode('latin-1','replace').decode('latin-1'))
 def header():
  nonlocal y
  y=H-48
  if show('show_logo') and template and template.logo:
   try:pdf.drawImage(ImageReader(io.BytesIO(base64.b64decode(template.logo))),W-130,y-8,width=85,height=36,preserveAspectRatio=True,mask='auto')
   except Exception:pass
  if show('show_company'):txt(margin,y,company.name,16,True);y-=28
  if show('show_title'):txt(margin,y,(template.title if template and template.title else ('FAKTUR PENJUALAN' if print_type=='invoice' else 'SURAT JALAN')),14,True);y-=24
  if cfg.get('extra_header'):txt(margin,y,cfg['extra_header'][:90],9);y-=18
  if show('show_number'):txt(margin,y,'Nomor: '+doc.number);y-=18
  if show('show_date'):txt(margin,y,'Tanggal: '+doc.date);y-=18
  if show('show_customer'):txt(margin,y,'Pelanggan: '+(party.name if party else '-'));y-=24
  pdf.line(margin,y,W-margin,y);y-=22
  txt(margin,y,'No.',9,True);txt(margin+32,y,'Barang / Jasa',9,True)
  if show('show_qty'):txt(margin+290,y,'Qty',9,True)
  if print_type=='invoice' and show('show_price'):txt(margin+350,y,'Harga',9,True)
  if print_type=='invoice' and show('show_total'):txt(margin+440,y,'Jumlah',9,True)
  y-=18
 header()
 subtotal=Decimal('0');tax=Decimal('0')
 for idx,line in enumerate(payload.get('items',[]),1):
  if y<110:pdf.showPage();header()
  item=master(s,u.company_id,'item',int(line['item_id']))
  q=Decimal(str(line['qty']));price=dec(line['price']);base=dec(q*price)-dec(line.get('discount',0))-dec(line.get('posted_invoice_discount',0));vat=dec(base*dec(line.get('tax_rate',0))/100)
  subtotal+=base;tax+=vat
  name=item.name[:42]
  txt(margin,y,str(idx),9);txt(margin+32,y,name,9)
  if show('show_qty'):txt(margin+290,y,format_quantity(q),9)
  if print_type=='invoice' and show('show_price'):txt(margin+350,y,f'{price:,.0f}',9)
  if print_type=='invoice' and show('show_total'):txt(margin+440,y,f'{base:,.0f}',9)
  y-=15
  wid=line_warehouse(line,doc.warehouse_id)
  if wid and json.loads(item.extra or '{}').get('type','goods')=='goods':
   warehouse=s.get(Master,wid)
   if warehouse and warehouse.company_id==u.company_id:txt(margin+32,y,'Gudang: '+warehouse.name[:40],8)
  y-=12
 if print_type=='invoice':
  if y<115:pdf.showPage();header()
  pdf.line(margin,y,W-margin,y);y-=22
  txt(margin+290,y,'Subtotal',10,True);txt(margin+440,y,f'{subtotal:,.0f}',10);y-=19
  if show('show_tax'):txt(margin+290,y,'PPN',10,True);txt(margin+440,y,f'{tax:,.0f}',10);y-=19
  if show('show_total'):txt(margin+290,y,'Total',11,True);txt(margin+440,y,f'{subtotal+tax:,.0f}',11,True)
 else:
  if y<125:pdf.showPage();header()
  if show('show_signature'):
   y-=45;txt(margin,y,'Diterima oleh,');txt(margin+310,y,'Diserahkan oleh,');y-=65
   txt(margin,y,'(____________________)');txt(margin+310,y,'(____________________)')
 if show('show_footer') and template and template.footer:
  txt(margin,38,template.footer[:90],8)
 if cfg.get('extra_footer'):txt(margin,24,cfg['extra_footer'][:90],8)
 pdf.save();output.seek(0)
 filename=('faktur-' if print_type=='invoice' else 'surat-jalan-')+str(doc.id)+'.pdf'
 return StreamingResponse(output,media_type='application/pdf',headers={'Content-Disposition':f'inline; filename="{filename}"'})

# New reports are read-only and tenant-scoped. An explicit analytics module
# permission is necessary for drill-down data; purchase-form endpoint also
# enforces access to the source module.
def analytics_currency(value):
 return 'Rp '+f'{cents(value):,.2f}'.replace(',','_').replace('.',',').replace('_','.')

ANALYTICS_TITLES={'smart_audit':'Smart Audit','price_intelligence':'Acis Price Intelligence','cash_explanation':'Ke Mana Uang Saya?'}
def analytics_period(name,start,end):
 end=transaction_date(end or business_today().isoformat())
 start=transaction_date(start or (end[:4]+'-01-01' if name=='price_intelligence' else end[:7]+'-01'))
 if start>end:raise HTTPException(400,'Tanggal awal tidak boleh melebihi tanggal akhir')
 return start,end

@app.get('/analytics/price_quote')
def price_quote(req:Request,item_id:int,end:str='',exclude_id:int=0,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','reports/price_intelligence');authorize(s,u,'view','documents/purchase');cid=u.company_id
 end=transaction_date(end or business_today().isoformat())
 start=(date.fromisoformat(end)-timedelta(days=min(365,date.fromisoformat(end).toordinal()-1))).isoformat()
 item=master(s,cid,'item',item_id)
 if exclude_id:
  d=owned(s,Document,exclude_id,cid)
  if d.kind!='purchase':raise HTTPException(400,'Dokumen bukan faktur pembelian')
 suppliers=s.query(Master).filter_by(company_id=cid,kind='supplier').all()
 docs=s.query(Document).filter(Document.company_id==cid,Document.kind=='purchase',Document.status=='posted',Document.date>=start,Document.date<=end).all()
 result=price_intelligence(docs,[item],suppliers,item_id,start,end,exclude_id=exclude_id)
 stats=result['stats']
 # Decimal strings preserve the accounting values and avoid float conversion.
 def price(v):return format(cents(v),'f')
 return JSONResponse({'item':item.name,'start':start,'end':end,'count':stats['count'] if stats else 0,
  'skipped':len(result['skipped']),'latest_gross':price(stats['latest_gross']) if stats else None,
  'latest_date':stats['latest_date'] if stats else None,'latest_supplier':stats['latest_supplier'] if stats else None,
  'low_gross':price(stats['low_gross']) if stats else None,'latest_net':price(stats['latest']) if stats else None,
  'suppliers':[{'supplier':g['supplier'],'date':g['date'],'gross':price(g['latest_gross']),'net':price(g['latest']),'count':g['count']} for g in result['suppliers'][:5]]},
  headers={'Cache-Control':'no-store'})

def analytics_report(req,s,u,name,start,end,item_id,supplier_id,format):
 cid=u.company_id;start,end=analytics_period(name,start,end)
 context=dict(analytics_name=name,report_start=start,report_end=end,amoney=analytics_currency)
 if name=='price_intelligence':
  items=s.query(Master).filter_by(company_id=cid,kind='item').order_by(Master.name,Master.code).all()
  suppliers=s.query(Master).filter_by(company_id=cid,kind='supplier').order_by(Master.name,Master.code).all()
  if item_id and item_id not in [i.id for i in items]:raise HTTPException(404,'Barang / jasa tidak ditemukan')
  if supplier_id and supplier_id not in [i.id for i in suppliers]:raise HTTPException(404,'Pemasok tidak ditemukan')
  docs=s.query(Document).filter(Document.company_id==cid,Document.kind=='purchase',Document.status=='posted',Document.date>=start,Document.date<=end).all() if item_id else []
  result=price_intelligence(docs,items,suppliers,item_id,start,end,supplier_id)
  context.update(price_result=result,price_items=items,price_suppliers=suppliers,price_item_id=item_id,price_supplier_id=supplier_id,
                 price_item=next((i for i in items if i.id==item_id),None))
 else:
  accounts=s.query(Master).filter_by(company_id=cid,kind='coa').all()
  items=s.query(Master).filter_by(company_id=cid,kind='item').all()
  journals=s.query(Journal).filter(Journal.company_id==cid,Journal.date<=end).all()
  if name=='cash_explanation':
   result=cash_bridge(accounts,items,journals,start,end);context.update(bridge=result)
  else:
   warehouses=s.query(Master).filter_by(company_id=cid,kind='warehouse').all()
   parties=s.query(Master).filter(Master.company_id==cid,Master.kind.in_(('customer','supplier'))).all()
   docs=s.query(Document).filter(Document.company_id==cid,Document.date<=end).all()
   stocks=s.query(Stock).filter(Stock.company_id==cid,Stock.date<=end).all()
   links={x.journal_id:x.party_id for x in s.query(JournalParty).join(Journal,Journal.id==JournalParty.journal_id).filter(JournalParty.company_id==cid,Journal.company_id==cid,Journal.date>=start,Journal.date<=end)}
   result=smart_audit(accounts,items,warehouses,parties,docs,journals,stocks,links,start,end);context.update(audit_result=result)
 if format!='html':
  raise HTTPException(400,'Analisis ini tersedia dalam tampilan web. Gunakan fungsi cetak browser bila diperlukan.')
 return page(req,s,ANALYTICS_TITLES[name],**context)

def detail_report(req,s,u,name,start,end,item_id,warehouse_id,format):
 cid=u.company_id;valuation=name=='valuation_detail'
 end=transaction_date(end or business_today().isoformat());start=transaction_date(start or end[:4]+'-01-01')
 if start>end:raise HTTPException(400,'Periode tidak valid')
 items={x.id:x for x in s.query(Master).filter_by(company_id=cid,kind='item').order_by(Master.code) if json.loads(x.extra or '{}').get('type','goods')=='goods'}
 warehouses={x.id:x for x in s.query(Master).filter_by(company_id=cid,kind='warehouse').order_by(Master.code)}
 if item_id and item_id not in items:raise HTTPException(404,'Barang tidak ditemukan')
 if warehouse_id and (valuation or warehouse_id not in warehouses):raise HTTPException(400,'Filter gudang tidak valid')
 docs={x.id:x for x in s.query(Document).filter_by(company_id=cid,status='posted').filter(Document.date<=end)}
 q=s.query(Stock).filter(Stock.company_id==cid,Stock.date<=end,Stock.doc_id.in_(s.query(Document.id).filter_by(company_id=cid,status='posted')))
 if item_id:q=q.filter(Stock.item_id==item_id)
 if warehouse_id:q=q.filter(Stock.warehouse_id==warehouse_id)
 groups=inventory_detail(q.all(),items,warehouses,docs,start,end,valuation)
 period=f'Periode {start} s.d. {end}'
 if format!='html':return export_detail(name,s.get(Company,cid).name,period,groups,format)
 return page(req,s,DETAIL_TITLES[name],inventory_detail_name=name,inventory_groups=groups,detail_items=items.values(),detail_warehouses=warehouses.values(),detail_item_id=item_id,detail_warehouse_id=warehouse_id,report_start=start,report_end=end,report_period=period)

RECON_PATH='/reports/bank_reconciliation'
RECON_MODULE='reports/bank_reconciliation'
def recon_user(req,s,action='view',csrf=None):
 u=user(req,s);authorize(s,u,action,RECON_MODULE)
 if action!='view':
  billing_csrf(req,csrf);lock_company_ledger(s,u.company_id)
 if not is_pro(s,u.company_id):raise HTTPException(403,'Smart Bank Reconciliation khusus paket PRO')
 return u
def recon_account(s,cid,account_id):
 a=master(s,cid,'coa',account_id)
 if account_type(a)!='bank':raise HTTPException(400,'Pilih akun bertipe Bank')
 return a
def recon_books(s,cid,account_id,start=None,end=None):
 q=s.query(Journal).filter_by(company_id=cid,account_id=account_id)
 if start:q=q.filter(Journal.date>=start)
 if end:q=q.filter(Journal.date<=end)
 js=q.all()
 docs={d.id:d for d in s.query(Document).filter(Document.company_id==cid,Document.id.in_({j.doc_id for j in js}))}
 return br.book_entries(js,docs)
def recon_redirect(account_id,start='',end=''):
 return go(RECON_PATH+f'?account_id={account_id}&start={start}&end={end}')
def recon_window(start,end):
 lo=max(date.min.toordinal(),date.fromisoformat(start).toordinal()-3)
 hi=min(date.max.toordinal(),date.fromisoformat(end).toordinal()+3)
 return date.fromordinal(lo).isoformat(),date.fromordinal(hi).isoformat()
@app.get(RECON_PATH)
def reconciliation(req:Request,account_id:int=0,start:str='',end:str='',s=Depends(db)):
 u=recon_user(req,s);cid=u.company_id
 end=transaction_date(end or business_today().isoformat());start=transaction_date(start or end[:7]+'-01')
 if start>end:raise HTTPException(400,'Periode tidak valid')
 accounts=[a for a in s.query(Master).filter_by(company_id=cid,kind='coa').order_by(Master.code) if account_type(a)=='bank']
 if account_id:recon_account(s,cid,account_id)
 elif accounts:account_id=accounts[0].id
 rows=[];books=[];batches=[];summary=dict(incoming=ZERO,outgoing=ZERO,book_in=ZERO,book_out=ZERO,matched=0,unmatched=0,difference=ZERO)
 if account_id:
  lo,hi=recon_window(start,end)
  entries=recon_books(s,cid,account_id,lo,hi)
  all_rows=s.query(BankStatementRow).filter_by(company_id=cid,account_id=account_id).order_by(BankStatementRow.date,BankStatementRow.id).all()
  occupied={r.match_doc_id for r in all_rows if r.match_doc_id}
  valid={r.match_doc_id for r in all_rows if r.match_doc_id in entries and r.match_signature==entries[r.match_doc_id]['signature']}
  for r in all_rows:
   if not start<=r.date<=end:continue
   e=entries.get(r.match_doc_id)
   confirmed=bool(e and r.match_signature==e['signature'])
   options=br.match_candidates(r,entries,occupied) if not r.match_doc_id else []
   rows.append(dict(row=r,confirmed=confirmed,stale=bool(r.match_doc_id and not confirmed),match=e if confirmed else None,candidates=options))
   summary['matched' if confirmed else 'unmatched']+=1
   summary['incoming']+=max(ZERO,r.amount);summary['outgoing']+=max(ZERO,-r.amount)
  for e in sorted(entries.values(),key=lambda v:(v['date'],v['id'])):
   if not start<=e['date']<=end:continue
   summary['book_in']+=max(ZERO,e['amount']);summary['book_out']+=max(ZERO,-e['amount'])
   if e['id'] not in valid:books.append(e)
  summary['difference']=summary['incoming']-summary['outgoing']-summary['book_in']+summary['book_out']
  batchids={x['row'].batch_id for x in rows}
  for b in s.query(BankStatementBatch).filter(BankStatementBatch.company_id==cid,BankStatementBatch.account_id==account_id,BankStatementBatch.id.in_(batchids)).order_by(BankStatementBatch.id.desc()):
   brs=[r for r in all_rows if r.batch_id==b.id]
   batches.append(dict(id=b.id,start=min(r.date for r in brs),end=max(r.date for r in brs),count=len(brs)))
 return page(req,s,'Smart Bank Reconciliation',recon_page=True,recon_accounts=accounts,recon_account_id=account_id,recon_rows=rows,recon_books=books,recon_summary=summary,recon_batches=batches,recon_csrf=billing_token(req),report_start=start,report_end=end,recon_notice=req.session.pop('recon_notice',''))
@app.get(RECON_PATH+'/template.xlsx')
def recon_template(req:Request,s=Depends(db)):
 recon_user(req,s)
 return Response(br.template_bytes(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="template_rekening_koran.xlsx"'})
@app.post(RECON_PATH+'/import')
def recon_import(req:Request,account_id:int=Form(...),csrf:str=Form(...),file:UploadFile=File(...),s=Depends(db)):
 u=recon_user(req,s,'create',csrf);cid=u.company_id;recon_account(s,cid,account_id)
 try:rows=br.read_statement(file.file.read(br.MAX_BYTES+1))
 except ValueError as exc:raise HTTPException(400,str(exc))
 digest=br.statement_digest(rows)
 if s.query(BankStatementBatch).filter_by(company_id=cid,account_id=account_id,digest=digest).first():raise HTTPException(400,'File dengan mutasi yang sama sudah diimpor')
 # Prevent importing overlapping bank days by mistake; one complete statement per day.
 dates={r['date'] for r in rows}
 if s.query(BankStatementRow.id).filter(BankStatementRow.company_id==cid,BankStatementRow.account_id==account_id,BankStatementRow.date.in_(dates)).first():raise HTTPException(400,'Ada tanggal mutasi yang sudah diimpor. Hapus batch sebelumnya dahulu jika perlu koreksi, atau impor tanggal baru saja.')
 batch=BankStatementBatch(company_id=cid,account_id=account_id,digest=digest);s.add(batch);s.flush()
 for r in rows:s.add(BankStatementRow(company_id=cid,account_id=account_id,batch_id=batch.id,**r))
 audit(s,u,'import','bank_reconciliation',batch.id,f'{len(rows)} mutasi rekening')
 s.commit();req.session['recon_notice']=f'{len(rows)} mutasi berhasil diimpor.'
 return recon_redirect(account_id,min(dates),max(dates))
@app.post(RECON_PATH+'/{rid}/match')
def recon_match(req:Request,rid:int,doc_id:int=Form(...),csrf:str=Form(...),start:str=Form(''),end:str=Form(''),s=Depends(db)):
 u=recon_user(req,s,'edit',csrf);cid=u.company_id
 r=owned(s,BankStatementRow,rid,cid);recon_account(s,cid,r.account_id)
 start=transaction_date(start or r.date);end=transaction_date(end or r.date)
 if start>end:raise HTTPException(400,'Periode tidak valid')
 if r.match_doc_id:raise HTTPException(400,'Batalkan pencocokan lama terlebih dahulu')
 lo,hi=recon_window(r.date,r.date)
 entries=recon_books(s,cid,r.account_id,lo,hi)
 occupied={x.match_doc_id for x in s.query(BankStatementRow).filter_by(company_id=cid,account_id=r.account_id) if x.match_doc_id}
 e=next((e for e in br.match_candidates(r,entries,occupied) if e['id']==doc_id),None)
 if not e:raise HTTPException(400,'Transaksi tidak cocok atau sudah direkonsiliasi. Muat ulang halaman.')
 r.match_doc_id=doc_id;r.match_signature=e['signature'];audit(s,u,'match','bank_reconciliation',r.id,e['number']);s.commit()
 req.session['recon_notice']='Pencocokan berhasil dikonfirmasi.'
 return recon_redirect(r.account_id,transaction_date(start or r.date),transaction_date(end or r.date))
@app.post(RECON_PATH+'/{rid}/unmatch')
def recon_unmatch(req:Request,rid:int,csrf:str=Form(...),start:str=Form(''),end:str=Form(''),s=Depends(db)):
 u=recon_user(req,s,'edit',csrf);r=owned(s,BankStatementRow,rid,u.company_id)
 start=transaction_date(start or r.date);end=transaction_date(end or r.date)
 if start>end:raise HTTPException(400,'Periode tidak valid')
 r.match_doc_id=None;r.match_signature=None;audit(s,u,'unmatch','bank_reconciliation',r.id);s.commit()
 req.session['recon_notice']='Pencocokan dibatalkan. Jurnal tidak berubah.'
 return recon_redirect(r.account_id,transaction_date(start or r.date),transaction_date(end or r.date))
@app.post(RECON_PATH+'/batch/{bid}/delete')
def recon_delete(req:Request,bid:int,csrf:str=Form(...),start:str=Form(''),end:str=Form(''),s=Depends(db)):
 u=recon_user(req,s,'delete',csrf);b=owned(s,BankStatementBatch,bid,u.company_id)
 aid=b.account_id
 start=transaction_date(start) if start else '';end=transaction_date(end) if end else ''
 if start and end and start>end:raise HTTPException(400,'Periode tidak valid')
 s.query(BankStatementRow).filter_by(company_id=u.company_id,batch_id=bid).delete(synchronize_session=False)
 audit(s,u,'delete','bank_reconciliation',bid,'Hapus batch rekening koran (tanpa perubahan jurnal)');s.delete(b);s.commit()
 req.session['recon_notice']='Batch mutasi dan pencocokan terkait telah dihapus. Jurnal tetap utuh.'
 return recon_redirect(aid,transaction_date(start) if start else '',transaction_date(end) if end else '')


@app.get('/reports/{name}')
def report(req:Request,name:str,format:str='html',start:str='',end:str='',account_id:int=0,item_id:int=0,supplier_id:int=0,warehouse_id:int=0,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','reports/'+name);cid=u.company_id
 if format not in ('html','xlsx','pdf'):raise HTTPException(400,'Format laporan tidak valid')
 if format in ('xlsx','pdf') and not is_pro(s,cid):raise HTTPException(403,'Ekspor Excel dan PDF hanya tersedia pada paket PRO')
 if name in ('valuation','valuation_detail','bank_reconciliation') and not is_pro(s,cid):raise HTTPException(403,'Fitur ini khusus paket PRO')
 if name in DETAIL_TITLES:return detail_report(req,s,u,name,start,end,item_id,warehouse_id,format)
 if name=='cashflow' and not is_pro(s,cid):raise HTTPException(403,'Laporan Arus Kas tersedia pada paket PRO')
 if name in ('assets',):raise HTTPException(404,'Modul aset tetap tidak tersedia')
 if name in ANALYTICS_TITLES:return analytics_report(req,s,u,name,start,end,item_id,supplier_id,format)
 if name in ('receivables','payables'):
  # All journal amounts on AP/AR accounts reconcile to the account ledger.
  today=business_today().isoformat();end=transaction_date(end or today);start=transaction_date(start or end[:4]+'-01-01')
  if start>end:raise HTTPException(400,'Periode tidak valid')
  typ='receivable' if name=='receivables' else 'payable'
  accounts=[a for a in s.query(Master).filter_by(company_id=cid,kind='coa') if account_type(a)==typ]
  parties=s.query(Master).filter_by(company_id=cid,kind='customer' if typ=='receivable' else 'supplier').all()
  js=s.query(Journal).filter(Journal.company_id==cid,Journal.account_id.in_([a.id for a in accounts]),Journal.date<=end).order_by(Journal.date,Journal.id).all()
  links={x.journal_id:x.party_id for x in s.query(JournalParty).join(Journal,Journal.id==JournalParty.journal_id).filter(JournalParty.company_id==cid,Journal.company_id==cid,Journal.account_id.in_([a.id for a in accounts]),Journal.date<=end)}
  docs=s.query(Document).filter_by(company_id=cid).all()
  groups,totals=party_ledger(typ,accounts,parties,js,docs,links,start,end)
  title='Buku Piutang' if typ=='receivable' else 'Buku Hutang'
  period='Periode '+start+' s.d. '+end
  notes=['Saldo positif menunjukkan '+('piutang' if typ=='receivable' else 'hutang')+'; saldo negatif tetap ditampilkan. Saldo awal mencakup seluruh jurnal sebelum periode.']
  if any(g['party_id']==0 for g in groups):notes.append('Kelompok Tanpa '+('pelanggan' if typ=='receivable' else 'pemasok')+' berisi jurnal lama tanpa relasi pihak yang valid. Nilainya tetap masuk total agar cocok dengan Buku Besar.')
  if format in ('xlsx','pdf'):
   rows=party_export_rows(groups,totals)
   exporter=export_xlsx if format=='xlsx' else export_pdf
   return exporter(title,s.get(Company,cid).name,period,rows,notes,'ledger',filename=name)
  return page(req,s,title,report_name=name,party_groups=groups,party_totals=totals,party_label='Pelanggan' if typ=='receivable' else 'Pemasok',report_start=start,report_end=end,report_period=period,financial_notes=notes)
 if name=='bank':
  accounts=s.query(Master).filter_by(company_id=cid,kind='coa').order_by(Master.code).all()
  bank_accounts=[a for a in accounts if account_type(a) in ('cash','bank')]
  if account_id and account_id not in [a.id for a in bank_accounts]:raise HTTPException(400,'Pilih akun Kas atau Bank')
  selected=[a for a in bank_accounts if not account_id or a.id==account_id]
  today=date.today().isoformat();end=end or today;start=start or today[:4]+'-01-01'
  start=transaction_date(start);end=transaction_date(end)
  if start>end:raise HTTPException(400,'Periode tidak valid')
  rows=[];docs={d.id:d for d in s.query(Document).filter_by(company_id=cid).all()}
  for a in selected:
   js=s.query(Journal).filter_by(company_id=cid,account_id=a.id).order_by(Journal.date,Journal.id).all()
   opening=sum((dec(j.debit)-dec(j.credit) for j in js if j.date<start),ZERO)
   balance=opening
   rows.append(dict(kind='section',label=a.code+' — '+a.name,amount=None))
   rows.append(dict(kind='opening',label='Saldo awal',balance=opening))
   for j in js:
    if not start<=j.date<=end:continue
    balance+=dec(j.debit)-dec(j.credit)
    rows.append(dict(kind='detail',date=j.date,doc=docs[j.doc_id].number if j.doc_id in docs else '-',label=j.memo or (docs[j.doc_id].number if j.doc_id in docs else 'Jurnal'),debit=dec(j.debit),credit=dec(j.credit),balance=balance))
   rows.append(dict(kind='total',label='Saldo akhir '+a.name,balance=balance))
  title='Buku Kas dan Bank';period='Periode '+start+' s.d. '+end;company=s.get(Company,cid).name
  if format=='xlsx':return export_xlsx(title,company,period,rows,[], 'ledger')
  if format=='pdf':return export_pdf(title,company,period,rows,[], 'ledger')
  return page(req,s,title,report_name='bank',financial_rows=rows,financial_notes=[],report_start=start,report_end=end,report_account_id=account_id,report_accounts=bank_accounts,report_period=period)
 if name in ('profit','balance','ledger','cashflow'):
  today=date.today().isoformat();end=end or today;start=start or (today[:4]+'-01-01')
  if name=='balance':start='0001-01-01'
  start=transaction_date(start);end=transaction_date(end)
  if start>end:raise HTTPException(400,'Periode tidak valid')
  if name=='balance':
   ensure_system_coas(s,cid);s.commit()
  accounts=s.query(Master).filter_by(company_id=cid,kind='coa').all()
  journals=s.query(Journal).filter_by(company_id=cid).order_by(Journal.date,Journal.id).all()
  documents=s.query(Document).filter_by(company_id=cid).all()
  if account_id and not any(a.id==account_id for a in accounts):raise HTTPException(404,'Akun tidak ditemukan')
  rows,notes=report_model(name,accounts,journals,documents,start,end,account_id or None)
  titles={'profit':'Laporan Laba Rugi','balance':'Laporan Posisi Keuangan (Neraca)','ledger':'Buku Besar','cashflow':'Laporan Arus Kas'}
  title=titles[name];period=('Per '+end if name=='balance' else 'Periode '+start+' s.d. '+end)
  company=s.get(Company,cid).name
  if format=='xlsx':return export_xlsx(title,company,period,rows,notes,name)
  if format=='pdf':return export_pdf(title,company,period,rows,notes,name)
  if format!='html':raise HTTPException(400,'Format ekspor tidak dikenal')
  return page(req,s,title,report_name=name,financial_rows=rows,financial_notes=notes,report_start=start,report_end=end,report_account_id=account_id,report_accounts=sorted(accounts,key=lambda x:x.code),report_period=period)
 coa_rows=s.query(Master).filter_by(company_id=cid,kind='coa').all();am={x.id:x for x in coa_rows};js=s.query(Journal).filter_by(company_id=cid).order_by(Journal.date,Journal.id).all();ss=s.query(Stock).filter_by(company_id=cid).order_by(Stock.date,Stock.id).all();docs={x.id:x for x in s.query(Document).filter_by(company_id=cid)}
 data=[];heads=[]
 if name in ('journals','ledger','trial','profit','balance','cashflow','bank'):
  if name=='journals':heads=['Tanggal','Dokumen','Akun','Debit','Kredit'];data=[[x.date,docs[x.doc_id].number,am[x.account_id].code+' '+am[x.account_id].name,float(x.debit),float(x.credit)] for x in js]
  elif name=='ledger':heads=['Tanggal','Dokumen','Akun','Debit','Kredit'];data=[[x.date,docs[x.doc_id].number,am[x.account_id].code+' '+am[x.account_id].name,float(x.debit),float(x.credit)] for x in sorted(js,key=lambda z:(am[z.account_id].code,z.date,z.id))]
  elif name=='bank':heads=['Tanggal','Dokumen','Akun','Masuk','Keluar'];data=[[x.date,docs[x.doc_id].number,am[x.account_id].name,float(x.debit),float(x.credit)] for x in js if system_code(am[x.account_id]) in ('1000','1010')]
  else:
   totals={x.id:[ZERO,ZERO] for x in coa_rows}
   for j in js:totals[j.account_id][0]+=D(j.debit);totals[j.account_id][1]+=D(j.credit)
   if name=='trial':heads=['Kode','Akun','Debit','Kredit'];data=[[x.code,x.name,float(max(0,totals[x.id][0]-totals[x.id][1])),float(max(0,totals[x.id][1]-totals[x.id][0]))] for x in coa_rows]
   elif name=='profit':heads=['Kode','Akun','Saldo (Kredit - Debit)'];data=[[x.code,x.name,float(totals[x.id][1]-totals[x.id][0])] for x in coa_rows if json.loads(x.extra or '{}').get('type') in ('income','contra_income','expense')]
   elif name=='balance':heads=['Kode','Akun','Saldo (Debit - Kredit)'];data=[[x.code,x.name,float(totals[x.id][0]-totals[x.id][1])] for x in coa_rows if json.loads(x.extra or '{}').get('type') in ('asset','contra_asset','liability','equity')]
   else:heads=['Aktivitas','Jumlah'];data=[['Kas dan Bank - Saldo Bersih',float(sum((D(x.debit)-D(x.credit) for x in js if system_code(am[x.account_id]) in ('1000','1010')),ZERO))]]
 elif name in ('stock','valuation'):
  today=date.today().isoformat();end=end or today;start=start or today[:4]+'-01-01'
  start=transaction_date(start);end=transaction_date(end)
  if start>end:raise HTTPException(400,'Periode tidak valid')
  # All movement values come from posted Stock rows; opening is cumulative before start.
  heads=(['Kode','Barang','Gudang','Qty Awal','Qty Masuk','Qty Keluar','Qty Akhir'] if name=='stock' else
         ['Kode','Barang','Qty Awal','Nilai Awal','Qty Masuk','Nilai Masuk','Qty Keluar','Nilai Keluar','Qty Akhir','Nilai Akhir'])
  data=[]
  goods={x.id:x for x in s.query(Master).filter_by(company_id=cid,kind='item').all() if json.loads(x.extra or '{}').get('type','goods')=='goods'}
  warehouses={x.id:x for x in s.query(Master).filter_by(company_id=cid,kind='warehouse').all()}
  groups={}
  for st in ss:
   if st.item_id not in goods or st.date>end:continue
   key=(st.item_id,st.warehouse_id) if name=='stock' else st.item_id
   agg=groups.setdefault(key,{'oq':ZERO,'ov':ZERO,'iq':ZERO,'iv':ZERO,'outq':ZERO,'outv':ZERO})
   q=D(str(st.qty or 0));v=D(str(st.value or 0))
   if st.date<start:agg['oq']+=q;agg['ov']+=v
   elif q>=0:agg['iq']+=q;agg['iv']+=v
   else:agg['outq']+=-q;agg['outv']+=-v
  for key,agg in sorted(groups.items(),key=lambda z:(goods[z[0][0] if name=='stock' else z[0]].code,str(z[0]))):
   iid,wid=key if name=='stock' else (key,None)
   item=goods[iid];finalq=agg['oq']+agg['iq']-agg['outq'];finalv=agg['ov']+agg['iv']-agg['outv']
   if name=='stock':
    data.append([item.code,item.name,warehouses[wid].name if wid in warehouses else '—',float(agg['oq']),float(agg['iq']),float(agg['outq']),float(finalq)])
   else:
    data.append([item.code,item.name,float(agg['oq']),float(agg['ov']),float(agg['iq']),float(agg['iv']),float(agg['outq']),float(agg['outv']),float(finalq),float(finalv)])
 elif name=='assets':
  heads=['Kode','Aset','Harga Perolehan','Residu','Umur (bulan)','Penyusutan/Bulan'];data=[]
  for a in s.query(Master).filter_by(company_id=cid,kind='asset'):
   e=json.loads(a.extra or '{}');cost=dec(e.get('cost',0));res=dec(e.get('residual',0));life=int(e.get('months',1) or 1);data.append([a.code,a.name,float(cost),float(res),life,float(max(ZERO,(cost-res)/life))])
 else:raise HTTPException(404,'Laporan tidak ditemukan')
 quantity_columns={4,5,6,7} if name=='stock' else {3,5,7,9} if name=='valuation' else set()
 if format=='xlsx':
  wb=Workbook();ws=wb.active;ws.title='Laporan';ws.append(heads)
  for r in data:ws.append(r)
  for row in ws.iter_rows(min_row=2):
   for cell in row:
    if isinstance(cell.value,(int,float)):
     if cell.column in quantity_columns:cell.number_format='0' if float(cell.value).is_integer() else '0.####'
     else:cell.number_format='#,##0.00'
  out=io.BytesIO();wb.save(out);out.seek(0);return StreamingResponse(out,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':f'attachment; filename="{name}.xlsx"'})
 if format=='pdf':
  out=io.BytesIO();p=Canvas(out,pagesize=A4);y=800;p.setFont('Helvetica-Bold',15);p.drawString(35,y,'Laporan '+name);y-=30;p.setFont('Helvetica',8)
  for r in [heads]+data:
   if y<45:p.showPage();y=800;p.setFont('Helvetica',8)
   p.drawString(35,y,' | '.join((format_quantity(v) if i in quantity_columns else f'{v:,.2f}'.replace(',','_').replace('.',',').replace('_','.') if isinstance(v,(int,float)) else str(v))[:30] for i,v in enumerate(r,1))[:115]);y-=15
  p.save();out.seek(0);return StreamingResponse(out,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="{name}.pdf"'})
 return page(req,s,{'stock':'Laporan Mutasi Stok Barang','valuation':'Laporan Valuasi Persediaan'}.get(name,'Laporan '+name),report_name=name,heads=heads,rows=data,report_start=start,report_end=end)
@app.get('/settings-page')
def settings_page(req:Request,s=Depends(db)):
 u=user(req,s);authorize(s,u,'view','settings-page');return page(req,s,'Pengaturan Tema',theme_settings=True)
@app.post('/settings')
def settings(req:Request,theme:str=Form(...),s=Depends(db)):
 u=user(req,s);authorize(s,u,'edit','settings-page');c=s.get(Company,u.company_id)
 if theme not in ('ocean','emerald','dark','sand'):raise HTTPException(400,'Tema tidak dikenal')
 c.theme=theme;audit(s,u,'update','settings',c.id,'Ubah tema');s.commit();return go('/settings-page')
@app.post('/assets/{asset_id}/depreciate')
def depreciate(req:Request,asset_id:int,period:str=Form(...),s=Depends(db)):
 raise HTTPException(404,'Modul aset tetap dinonaktifkan')
 u=user(req,s);a=master(s,u.company_id,'asset',asset_id)
 try:period_date=date.fromisoformat(period+'-01')
 except:raise HTTPException(400,'Periode harus YYYY-MM')
 e=json.loads(a.extra or '{}');cost=dec(e.get('cost',0));res=dec(e.get('residual',0));life=int(e.get('months',0) or 0)
 if life<=0 or cost<res:raise HTTPException(400,'Isi extra aset: cost, residual, months yang valid')
 start=e.get('start',date.today().strftime('%Y-%m'))
 if period<start:raise HTTPException(400,'Periode sebelum tanggal mulai penyusutan')
 months=(int(period[:4])-int(start[:4]))*12+int(period[5:7])-int(start[5:7])+1
 if months<1 or months>life:raise HTTPException(400,'Periode di luar umur manfaat')
 number=f'DEP-{asset_id}-{period}'
 if s.query(Document).filter_by(company_id=u.company_id,number=number).first():raise HTTPException(400,'Penyusutan periode ini sudah dibuat')
 amount=dec((cost-res)/life)
 if months==life:amount=(cost-res)-amount*(life-1)
 doc=Document(company_id=u.company_id,kind='depreciation',number=number,date=period_date.isoformat(),memo=f'Penyusutan {a.name} {period}',payload=json.dumps({'amount':str(amount),'asset_id':asset_id}));s.add(doc);s.flush();record_transaction(s,doc);s.commit();return go('/reports/assets')


@app.get('/account/password')
def change_password_page(req:Request,s=Depends(db)):
 uid=req.session.get('uid');u=s.get(User,uid) if uid else None
 if not u or u.suspended:raise HTTPException(401,'Silakan login')
 return HTMLResponse('<!doctype html><html lang="id"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ganti Password</title><style>body{font-family:system-ui;background:#f2f7f3;padding:32px}form{max-width:420px;margin:8vh auto;background:white;padding:28px;border-radius:16px}input,button{box-sizing:border-box;width:100%;padding:12px;margin:8px 0}button{background:#0b8253;color:white;border:0;border-radius:8px}</style><form method="post"><h2>Ganti Password</h2><p>Masukkan password baru minimal 10 karakter.</p><input name="password" type="password" minlength="10" required autocomplete="new-password"><button>Simpan Password Baru</button></form></html>')
@app.post('/account/password')
def change_password(req:Request,password:str=Form(...),s=Depends(db)):
 uid=req.session.get('uid');u=s.get(User,uid) if uid else None
 if not u or u.suspended:raise HTTPException(401,'Silakan login')
 if len(password)<10:raise HTTPException(400,'Password minimal 10 karakter')
 u.password=ph.hash(password);u.must_change_password=False;s.commit();return go('/')

def render_admin_login(req,error='',status_code=200,expired=False,email=''):
 return tpl.TemplateResponse('admin_login.html',{'request':req,'error':error,'expired':expired,'email':email,'csrf':billing_token(req),'app_version':APP_VERSION},status_code=status_code)

@app.get('/platform-admin/login')
def platform_admin_login_page(req:Request,expired:bool=False):
 if admin_session_valid(req) and not expired:return go('/platform-admin')
 if req.session.get('platform_admin') and not admin_session_valid(req):req.session.clear()
 return render_admin_login(req,expired=expired)

@app.post('/platform-admin/login')
def platform_admin_login(req:Request,email:str=Form(...),password:str=Form(...),csrf:str=Form('')):
 admin_post_origin(req,csrf)
 admin_email,admin_password,admin_hash=configured_admin()
 if not admin_email or not (admin_password or admin_hash):
  return render_admin_login(req,'Admin belum dikonfigurasi. Periksa ADMIN_EMAIL dan ADMIN_PASSWORD atau ADMIN_PASSWORD_HASH pada Railway Variables.',503,email=email)
 if admin_password:
  password_ok=hmac.compare_digest(password.encode('utf-8'),admin_password.encode('utf-8'))
 else:
  try:password_ok=ph.verify(admin_hash,password)
  except Exception:password_ok=False
 if not (hmac.compare_digest(email.lower().strip().encode('utf-8'),admin_email.encode('utf-8')) and password_ok):
  return render_admin_login(req,'Email atau password administrator tidak sesuai. Gunakan kredensial admin di Railway.',401,email=email)
 # Only the dedicated administrator cookie is changed by these operations.
 req.session.clear();req.session['platform_admin']=True;req.session['admin_credential_tag']=admin_credential_tag(SESSION_SECRET,admin_email,admin_password,admin_hash);billing_token(req)
 return go('/platform-admin')
@app.post('/platform-admin/logout')
def platform_admin_logout(req:Request,csrf:str=Form('')):
 admin_required(req);admin_post_origin(req,csrf);req.session.clear();return go('/platform-admin/login')


# Easy Start: optional presentation only; all real transactions use the ledger
# engine and tenant permissions. Existing users are not backfilled.
def guide_allowed(s,u,kind):
 role,stored=role_permissions(s,u)
 return kind in es.TASKS and is_allowed(role,stored,doc_module(kind),'view') and is_allowed(role,stored,doc_module(kind),'create')
def guide_page(req,s,u,view,**ctx):
 c=s.get(Company,u.company_id);role,stored=role_permissions(s,u)
 can=lambda module,action='view':is_allowed(role,stored,module,action)
 response=tpl.TemplateResponse('easy_start.html',dict(request=req,user=u,company=c,view=view,csrf=billing_token(req),
  mode=experience_mode(s,u),pending=welcome_pending(s,u),tasks={k:v for k,v in es.TASKS.items() if guide_allowed(s,u,k)},
  can=can,today=business_today().isoformat(),cash=cash,app_version=APP_VERSION,**ctx))
 response.headers['Cache-Control']='private, no-store'
 return response
@app.get('/easy-start')
def easy_start_page(req:Request,s=Depends(db)):
 u=user(req,s);return guide_page(req,s,u,'welcome',module='welcome')
@app.get('/settings/experience')
def experience_settings(req:Request,s=Depends(db)):
 u=user(req,s);return guide_page(req,s,u,'mode',module='mode')
@app.post('/easy-start/choose')
def experience_choose(req:Request,csrf:str=Form(...),choice:str=Form(...),mode:str=Form(''),s=Depends(db)):
 u=user(req,s);billing_csrf(req,csrf)
 if choice not in ('skip','demo','mode',*es.TASKS) or mode not in ('','simple','complete'):raise HTTPException(400,'Pilihan tidak valid')
 if choice in es.TASKS and not guide_allowed(s,u,choice):raise HTTPException(403,'Hak akses transaksi tidak diizinkan')
 x=s.get(UserExperience,u.id)
 if not x:x=UserExperience(user_id=u.id,mode='complete',state='done');s.add(x)
 x.state='done'
 if mode:x.mode=mode;experience_event(s,u,'choice:'+mode)
 experience_event(s,u,'choice:'+choice)
 s.commit()
 return go('/easy-start/transaction?kind='+choice if choice in es.TASKS else '/easy-start/demo' if choice=='demo' else '/')
@app.get('/easy-start/demo')
def easy_demo(req:Request,panel:str='dashboard',s=Depends(db)):
 u=user(req,s)
 if panel not in ('dashboard','invoice','delivery','stock','reports','journal'):panel='dashboard'
 return guide_page(req,s,u,'demo',module='demo',panel=panel)
def guide_form(req,s,u,kind,error='',values=None,status=200):
 if not guide_allowed(s,u,kind):raise HTTPException(403,'Hak akses transaksi tidak diizinkan')
 cid=u.company_id;role,stored=role_permissions(s,u)
 allowed=lambda k:is_allowed(role,stored,'masters/'+k,'create')
 all_rows=s.query(Master).filter_by(company_id=cid,active=True).order_by(Master.code).all()
 grouped={k:[m for m in all_rows if m.kind==k] for k in ('coa','customer','item','warehouse')}
 accounts=[x for x in grouped['coa'] if account_type(x) in ('cash','bank')]
 counter=sorted((x for x in grouped['coa'] if account_type(x)==('income' if kind=='cash_in' else 'expense')),key=lambda x:(system_code(x)!=('4000' if kind=='cash_in' else '6000'),x.code))
 customers=grouped['customer'] if kind=='sale' else []
 items=[dict(id=x.id,name=x.name,code=x.code,price=json.loads(x.extra or '{}').get('sale_price','0'),type=json.loads(x.extra or '{}').get('type','goods')) for x in grouped['item']] if kind=='sale' else []
 response=guide_page(req,s,u,'transaction',module='quick',kind=kind,error=error,values=values or {},accounts=accounts,counter=counter,customers=customers,items=items,warehouses=grouped['warehouse'],create_customer=allowed('customer'),create_item=allowed('item'),quick_nonce=(values or {}).get('quick_nonce') if len((values or {}).get('quick_nonce',''))==16 and all(ch in '0123456789ABCDEF' for ch in (values or {}).get('quick_nonce','')) else secrets.token_hex(8).upper())
 response.status_code=status
 return response
@app.get('/easy-start/transaction')
def easy_transaction(req:Request,kind:str='cash_in',s=Depends(db)):
 u=user(req,s);return guide_form(req,s,u,kind)
def quick_master(s,u,kind,name,extra):
 authorize(s,u,'create','masters/'+kind)
 name=str(name or '').strip()
 if not name or len(name)>180:raise HTTPException(400,'Isi nama '+('pelanggan' if kind=='customer' else 'jasa')+' (maksimal 180 karakter).')
 enforce_master_limit(s,u.company_id,kind)
 # Explicit user-provided master data only. Codes are generated, not reused.
 prefix='PLG-' if kind=='customer' else 'JASA-'
 code=prefix+secrets.token_hex(5).upper()
 row=Master(company_id=u.company_id,kind=kind,code=code,name=name,extra=json.dumps(extra))
 s.add(row);s.flush();audit(s,u,'create',kind,row.id,code)
 return row
@app.post('/easy-start/transaction')
async def save_easy_transaction(req:Request,s=Depends(db)):
 u=user(req,s);f=await req.form();kind=str(f.get('kind',''));billing_csrf(req,f.get('csrf'))
 if not guide_allowed(s,u,kind):raise HTTPException(403,'Hak akses transaksi tidak diizinkan')
 values={k:str(f.get(k,''))[:180] for k in ('date','number','memo','amount','account','cash_bank_account','customer','customer_name','item','service_name','qty','price','warehouse','pay_method','due_date','tax_rate','quick_nonce')}
 cid=u.company_id
 try:
  lock_company_ledger(s,cid)
  date_value=transaction_date(f.get('date'))
  prefix={'cash_in':'KM','cash_out':'KK','sale':'FJ'}[kind]
  nonce=str(f.get('quick_nonce') or '')
  if len(nonce)!=16 or any(ch not in '0123456789ABCDEF' for ch in nonce):raise HTTPException(400,'Form sudah tidak valid. Buka kembali formulir transaksi cepat.')
  number=unique_document_number(s,cid,str(f.get('number') or '').strip() or prefix+'-'+date_value.replace('-','')+'-'+nonce)
  enforce_document_limit(s,cid,kind,date_value)
  party_id=warehouse_id=None
  if kind in ('cash_in','cash_out'):
   amount=dec(f.get('amount'))
   if amount<=0:raise HTTPException(400,'Nominal harus lebih besar dari nol.')
   account=account_for(s,cid,f.get('account') or '',('income',) if kind=='cash_in' else ('expense',))
   bank=account_for(s,cid,f.get('cash_bank_account') or '',('cash','bank'))
   payload={'amount':str(amount),'cash_bank_account':bank.code,'counter_lines':[{'account':account.code,'amount':str(amount)}]}
  else:
   price=dec(f.get('price'));qty=quantity_value(f.get('qty'));tax=dec(f.get('tax_rate'))
   if price<=0 or qty<=0 or tax not in (ZERO,D('11'),D('12')):raise HTTPException(400,'Isi jumlah dan harga positif serta tarif PPN yang valid.')
   if f.get('customer')=='new':
    party=quick_master(s,u,'customer',f.get('customer_name'),{})
   else:party=master(s,cid,'customer',form_id(f.get('customer')))
   party_id=party.id
   if f.get('item')=='new':
    item=quick_master(s,u,'item',f.get('service_name'),{'type':'service','sale_price':str(price),'income_account':account_for(s,cid,'4000',('income',)).code,'expense_account':account_for(s,cid,'6000',('expense',)).code,'cogs_account':account_for(s,cid,'5000',('cogs',)).code})
   else:item=master(s,cid,'item',form_id(f.get('item')))
   if json.loads(item.extra or '{}').get('type','goods')=='goods':
    warehouse_id=master(s,cid,'warehouse',form_id(f.get('warehouse'))).id
   if f.get('pay_method') not in ('cash','credit'):raise HTTPException(400,'Pilih cara pembayaran.')
   is_cash=f.get('pay_method')=='cash'
   bank=account_for(s,cid,f.get('cash_bank_account') or '',('cash','bank')).code if is_cash else ''
   due=transaction_date(f.get('due_date')) if not is_cash and f.get('due_date') else date_value
   if due<date_value:raise HTTPException(400,'Tanggal jatuh tempo tidak boleh sebelum tanggal faktur.')
   payload={'items':[{'item_id':item.id,'warehouse_id':warehouse_id or 0,'qty':str(qty),'price':str(price),'tax_rate':str(tax),'discount':'0'}],
    'control_account':account_for(s,cid,'1100',('receivable',)).code,'invoice_discount':'0','due_date':due,'salesman_id':0,'pay_cash':is_cash,'cash_bank_account':bank}
  doc=Document(company_id=cid,kind=kind,number=number,date=date_value,party_id=party_id,warehouse_id=warehouse_id,memo=str(f.get('memo') or '')[:1000],payload=json.dumps(payload))
  s.add(doc);s.flush();record_with_replay(s,u,doc)
  audit(s,u,'create','document',doc.id,doc.number);audit(s,u,'record','document',doc.id,doc.number)
  experience_event(s,u,'saved:'+page_module('/documents/'+kind),window=0)
  x=s.get(UserExperience,u.id)
  if x:x.state='done'
  s.commit()
  return go('/easy-start/success?did='+str(doc.id))
 except (HTTPException,IntegrityError) as exc:
  s.rollback()
  status=exc.status_code if isinstance(exc,HTTPException) else 409
  msg=str(exc.detail) if isinstance(exc,HTTPException) else 'Nomor atau kode sudah digunakan. Coba kembali.'
  experience_event(s,u,'error:'+page_module('/documents/'+kind)+':'+es.classify_error(status,msg));s.commit()
  return guide_form(req,s,u,kind,msg,values,status)
@app.get('/easy-start/success')
def easy_success(req:Request,did:int,s=Depends(db)):
 u=user(req,s);doc=owned(s,Document,did,u.company_id);authorize(s,u,'view',doc_module(doc.kind))
 if doc.status!='posted' or doc.kind not in es.TASKS:raise HTTPException(404,'Transaksi tidak ditemukan')
 return guide_page(req,s,u,'success',module='success',doc=doc,amount=dec(json.loads(doc.payload or '{}').get('amount',0)),task=es.TASKS[doc.kind])
@app.post('/experience/event')
def experience_track(req:Request,csrf:str=Form(...),event:str=Form(...),module:str=Form(''),device:str=Form(''),s=Depends(db)):
 u=user(req,s);billing_csrf(req,csrf)
 if event not in ('view','start') or module not in EXPERIENCE_LABELS:raise HTTPException(400,'Event tidak valid')
 experience_event(s,u,event+':'+module)
 if device in ('mobile','desktop','android'):experience_event(s,u,'device:'+device,window=3600)
 s.commit()
 return Response(status_code=204)


def usage_time(v):
 return (v+timedelta(hours=7)).strftime('%d/%m/%Y %H:%M WIB') if v else 'Belum tercatat'
def monitoring(s):
 events={}
 for uid,action,first,last in s.query(UsageEvent.user_id,UsageEvent.action,func.min(UsageEvent.created_at),func.max(UsageEvent.created_at)).group_by(UsageEvent.user_id,UsageEvent.action):
  events.setdefault(uid,{})[action]=(first,last)
 audits={}
 for uid,action,entity,last,count in s.query(Activity.user_id,Activity.action,Activity.entity,func.max(Activity.created_at),func.count(Activity.id)).group_by(Activity.user_id,Activity.action,Activity.entity):
  audits.setdefault(uid,[]).append((action,entity,last,count))
 return events,audits
def last_seen(events,audits,uid):
 dates=[v[1] for v in events.get(uid,{}).values()]+[v[2] for v in audits.get(uid,[])];return max((d for d in dates if d),default=None)
def activation_snapshot(ev,au):
 views={k:v for k,v in ev.items() if k.startswith('view:')}
 starts={k:v for k,v in ev.items() if k.startswith('start:')}
 saves={k:v for k,v in ev.items() if k.startswith('saved:')}
 errors={k:v for k,v in ev.items() if k.startswith('error:')}
 latest=lambda d:max(d.items(),key=lambda z:z[1][1],default=None)
 saved=bool(saves or any(e=='document' and a in ('create','import','record') for a,e,_,_ in au))
 return dict(welcome='view:welcome' in views,dashboard='view:dashboard' in views,
  demo='view:demo' in views,opened=bool(any(k.startswith(('view:d_','view:m_','view:quick')) for k in views)),
  started=bool(starts),saved=saved,report=bool(any(k.startswith('view:r_') for k in views) or 'report' in ev),
  last_view=latest(views),last_error=latest(errors),device=latest({k:v for k,v in ev.items() if k.startswith('device:')}))
def activation_cohort(s,events,audits):
 now=datetime.utcnow()
 cohort=s.query(UserExperience).filter(UserExperience.new_account==True,UserExperience.created_at>=now-timedelta(days=30)).all()
 snapshots=[activation_snapshot(events.get(x.user_id,{}),audits.get(x.user_id,[])) for x in cohort]
 mature={x.user_id:x.created_at for x in cohort if x.created_at<=now-timedelta(days=7)}
 returned=set()
 if mature:
  rows=s.query(UsageEvent.user_id,UsageEvent.created_at).filter(UsageEvent.user_id.in_(list(mature)),UsageEvent.created_at>=min(mature.values()),or_(UsageEvent.action=='login_return',UsageEvent.action.like('view:%'))).all()
  for uid,when in rows:
   start=mature[uid]
   if (when+timedelta(hours=7)).date()>(start+timedelta(hours=7)).date() and when<=start+timedelta(days=7):returned.add(uid)
 return {'total':len(cohort),**{k:sum(x[k] for x in snapshots) for k in ('welcome','dashboard','demo','opened','started','saved','report')},'mature':len(mature),'returned':len(returned)}
def experience_detail_html(ev,au):
 snap=activation_snapshot(ev,au)
 html=['<section><h2>Aktivasi penggunaan</h2><p>Diukur dari penggunaan nyata, bukan kewajiban mengatur semua master data.</p>']
 for name,label in [('welcome','Panduan awal terbuka'),('dashboard','Dashboard berhasil terbuka'),('demo','Mencoba demo'),('opened','Membuka modul / transaksi cepat'),('started','Mulai mengisi formulir'),('saved','Berhasil mencatat transaksi'),('report','Membuka laporan')]:
  html.append('<p>'+('✓ ' if snap[name] else '○ ')+label+(' — Tercatat' if snap[name] else ' — Belum tercatat')+'</p>')
 for label,k in [('Halaman terakhir','last_view'),('Perangkat terakhir','device'),('Kendala terakhir','last_error')]:
  item=snap[k]
  html.append('<p><b>'+label+':</b> '+(escape(es.event_label(item[0],EXPERIENCE_LABELS))+' · '+usage_time(item[1][1]) if item else 'Belum terukur')+'</p>')
 html.append('<p>Pelacakan halaman/perangkat/formulir mulai v3.8.0. Data sebelumnya belum tentu memiliki jejak ini. Kendala hanya dicatat sebagai kategori, tanpa isi transaksi.</p></section>')
 return ''.join(html)
@app.get('/platform-admin/user/{uid}/activity')
def admin_activity(req:Request,uid:int,s=Depends(db)):
 admin_required(req);u=s.get(User,uid)
 if not u:raise HTTPException(404,'Pengguna tidak ditemukan')
 c=s.get(Company,u.company_id);events,audits=monitoring(s);ev=events.get(uid,{});au=audits.get(uid,[])
 def done(action,entity=None):return any(a==action and (entity is None or e==entity) for a,e,_,_ in au)
 steps=[('Akun terdaftar',True),('Sesi login tercatat (termasuk daftar)','login' in ev),('Tanggal mulai pakai perusahaan',bool(c and c.cutoff_date)),('Mengatur COA',any(e=='coa' and a in ('create','edit','preset','import') for a,e,_,_ in au)),('Input master data',any(e in ('customer','supplier','item') and a in ('create','import') for a,e,_,_ in au)),('Membuat / impor transaksi',done('create','document') or done('import','document')),('Mencatat jurnal/mutasi stok',done('record','document') or done('post','document')),('Membuka laporan','report' in ev)]
 counts=s.query(Document.kind,func.count(Document.id)).filter_by(company_id=u.company_id).group_by(Document.kind).all()
 masters=s.query(Master.kind,func.count(Master.id)).filter_by(company_id=u.company_id).group_by(Master.kind).all()
 out=['<!doctype html><html lang="id"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Monitoring Aktivitas</title><style>body{font:15px system-ui;background:#f3f7f4;color:#183a2c;max-width:900px;margin:auto;padding:24px}section{background:white;padding:20px;margin:16px 0;border-radius:14px}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:8px;border-bottom:1px solid #ddd}a{color:#087e50}progress{width:100%;accent-color:#087e50}</style><a href="/platform-admin">← Panel Admin</a><h1>Monitoring Aktivitas</h1><section><h2>'+escape(u.email)+'</h2><p>'+escape(c.name if c else '-')+'</p><p>Daftar: '+usage_time(ev.get('register',(None,None))[0])+'<br>Login terakhir: '+usage_time(ev.get('login',(None,None))[1])+'<br>Aktivitas terakhir tercatat: '+usage_time(last_seen(events,audits,uid))+'</p></section>']
 out.append(experience_detail_html(ev,au))
 n=sum(ok for _,ok in steps);out.append(f'<section><h2>Checklist pengaturan (opsional): {n}/8 ({round(n/8*100)}%)</h2><progress value="{n}" max="8"></progress>')
 for label,ok in steps:out.append('<p>'+('✓ ' if ok else '○ ')+escape(label)+(' — Selesai' if ok else ' — Belum tercatat')+'</p>')
 out.append('</section><section><h2>Statistik perusahaan (semua anggota)</h2><table>')
 for k,n in masters+counts:out.append(f'<tr><td>{escape(k)}</td><td>{n}</td></tr>')
 out.append('</table></section><section><h2>50 aktivitas terakhir pengguna</h2><table><tr><th>Waktu WIB</th><th>Tindakan</th><th>Modul</th></tr>')
 rows=[(x.created_at,x.action,x.entity) for x in s.query(Activity).filter_by(user_id=uid,company_id=u.company_id).order_by(Activity.created_at.desc()).limit(50)]+[(x.created_at,x.action,'aplikasi') for x in s.query(UsageEvent).filter_by(user_id=uid,company_id=u.company_id).order_by(UsageEvent.created_at.desc()).limit(50)]
 for when,action,entity in sorted(rows,key=lambda r:r[0] or datetime.min,reverse=True)[:50]:out.append(f'<tr><td>{usage_time(when)}</td><td>{escape(es.event_label(action or '',EXPERIENCE_LABELS))}</td><td>{escape(entity or "")}</td></tr>')
 out.append('</table><p>Riwayat login dan laporan mulai tercatat sejak v2.3. Tidak menampilkan nominal atau isi transaksi.</p></section></html>');return HTMLResponse(''.join(out))

def admin_html(req,s,notice=''):
 admin_required(req)
 csrf_input='<input type="hidden" name="csrf" value="'+escape(billing_token(req),quote=True)+'">'
 companies=s.query(Company).order_by(Company.id.desc()).all()
 users=s.query(User).order_by(User.id.desc()).all();users_by_company={}
 for u in users:users_by_company.setdefault(u.company_id,[]).append(u)
 out=['<!doctype html><html lang="id"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Panel Admin aciscounting.id</title><style>body{font:14px system-ui;background:#f3f7f4;color:#183a2c;margin:0;padding:24px}main{max-width:1150px;margin:auto}header{display:flex;justify-content:space-between}section{background:white;padding:20px;margin:16px 0;border-radius:14px;box-shadow:0 2px 10px #1231}table{width:100%;border-collapse:collapse}th,td{text-align:left;border-bottom:1px solid #ddd;padding:9px}button,input{padding:8px;border-radius:6px}button{background:#087f51;color:white;border:0;cursor:pointer}form{display:inline-block;margin:3px}.muted{color:#65786d}.danger{background:#a33}.scroll{overflow:auto}</style><main><header><h1>Panel Admin aciscounting.id</h1><form action="/platform-admin/logout" method="post">'+csrf_input+'<button>Keluar</button></form></header><p class="muted">Aktivasi PRO manual · '+PRO_MONTHLY_PRICE_LABEL+'/bulan · '+PRO_PRICE_LABEL+'/tahun · Akun baru otomatis FREE</p>']
 notice=notice or req.session.pop('admin_notice','')
 if notice:out.append('<section role="status" style="border-left:4px solid #087f51">'+escape(notice)+'</section>')
 counts=billing_counts(s)
 out.append(f'<section><h2>Billing &amp; Subscription</h2><p><strong id="billing-review-count">{counts["pending"]}</strong> bukti pembayaran menunggu verifikasi · <strong id="billing-overdue-count">{counts["overdue"]}</strong> melampaui target 24 jam</p><a href="/platform-admin/billing" style="display:inline-block;background:#087f51;color:white;padding:10px 14px;border-radius:8px;text-decoration:none">Buka Monitoring Pembayaran</a></section><script src="/static/billing-admin.js?v=362"></script>')
 events,audits=monitoring(s)
 active=sum(bool(last_seen(events,audits,u.id) and last_seen(events,audits,u.id)>=datetime.utcnow()-timedelta(days=7)) for u in users)
 pro=sum(is_pro(s,c.id) for c in companies)
 out.append(f'<section><h2>Ringkasan penggunaan</h2><p>Total pengguna: <b>{len(users)}</b> · Perusahaan FREE: <b>{len(companies)-pro}</b> · PRO: <b>{pro}</b> · Pengguna aktif tercatat 7 hari: <b>{active}</b></p></section>')
 funnel=activation_cohort(s,events,audits)
 out.append('<section><h2>Aktivasi akun baru · 30 hari terakhir</h2><p>Hanya pendaftar sejak v3.8.0. Pengguna lama tidak dihitung dalam funnel baru.</p><table><tr><th>Tahap</th><th>Pengguna</th></tr>')
 for key,label in [('total','Terdaftar'),('welcome','Panduan awal terbuka'),('dashboard','Dashboard terbuka'),('demo','Mencoba demo'),('opened','Membuka modul'),('started','Mulai mengisi'),('saved','Transaksi berhasil dicatat'),('report','Membuka laporan')]:
  n=funnel[key];percent=f' ({round(n/funnel["total"]*100)}%)' if funnel['total'] else ''
  out.append(f'<tr><td>{label}</td><td>{n}{percent}</td></tr>')
 out.append(f'</table><p>Kembali di hari berbeda dalam 7 hari pertama: <b>{funnel["returned"]}/{funnel["mature"]}</b> akun yang sudah melewati masa observasi 7 hari.</p><p class="muted">Tahapan dapat tidak berurutan (misalnya langsung membuat transaksi). Browser yang memblokir JavaScript bisa tidak tercatat pada tahap tampilan.</p></section>')
 with_phone=sum(bool(contact_phone(u.whatsapp)) for u in users)
 out.append(f'<section><h2>Kontak Pendaftar</h2><p><b>{with_phone}</b> pengguna memiliki nomor WhatsApp · <b>{len(users)-with_phone}</b> belum diisi</p><a href="/platform-admin/contacts" style="display:inline-block;background:#087f51;color:white;padding:10px 14px;border-radius:8px;text-decoration:none">Kelola Kontak Pendaftar</a></section>')
 out.append('<section class="scroll"><table><tr><th>Perusahaan</th><th>Pengguna</th><th>Paket</th><th>PRO sampai</th><th>Tindakan</th></tr>')
 for c in companies:
  plan='PRO' if is_pro(s,c.id) else 'FREE'
  out.append('<tr><td>'+escape(c.name)+'<br><small>#'+str(c.id)+'</small></td><td>')
  for u in users_by_company.get(c.id,[]):
   out.append('<div>'+escape(u.email)+' — '+escape(u.name or '')+(' (SUSPEND)' if u.suspended else '')+'<br>')
   phone=contact_phone(u.whatsapp)
   if phone:out.append('<div style="margin:5px 0">WhatsApp: <a href="'+escape(wa_link(phone),quote=True)+'" target="_blank" rel="noopener noreferrer">'+escape(phone)+'</a></div>')
   else:out.append('<div class="muted">WhatsApp: Belum diisi</div>')
   out.append('<p>Login: '+usage_time(events.get(u.id,{}).get('login',(None,None))[1])+'<br>Aktivitas: '+usage_time(last_seen(events,audits,u.id))+'<br><a href="/platform-admin/user/'+str(u.id)+'/activity">Detail Aktivitas</a></p>')
   out.append('<form method="post" action="/platform-admin/user/'+str(u.id)+'/reset">'+csrf_input+'<button>Reset Password</button></form>')
   out.append('<form method="post" action="/platform-admin/user/'+str(u.id)+'/suspend">'+csrf_input+'<button class="danger">'+('Aktifkan' if u.suspended else 'Suspend')+'</button></form></div>')
  out.append('</td><td>'+plan+'</td><td>'+escape(c.pro_until or '-')+'</td><td>')
  active_bill=open_invoice(s,c.id)
  if active_bill:out.append('<a href="/platform-admin/billing/'+str(active_bill.id)+'">Verifikasi invoice '+escape(active_bill.number)+'</a>')
  else:out.append('<form method="post" action="/platform-admin/company/'+str(c.id)+'/pro" onsubmit="return confirm(&quot;Aktivasi khusus tanpa invoice pembayaran? Pilihan paket akan menambah masa berlaku.&quot;)"><input type="hidden" name="csrf" value="'+escape(billing_token(req))+'"><input type="hidden" name="expected_state" value="'+activation_state(c)+'"><button type="submit" name="billing_cycle" value="monthly">Aktifkan 1 bulan</button> <button type="submit" name="billing_cycle" value="annual">Aktifkan 1 tahun</button><small style="display:block">Manual, tanpa invoice</small></form>')
  out.append('<form method="post" action="/platform-admin/company/'+str(c.id)+'/free">'+csrf_input+'<button class="danger">Ubah ke FREE</button></form></td></tr>')
 out.append('</table></section></main></html>')
 return HTMLResponse(''.join(out),headers={'Cache-Control':'private, no-store','Referrer-Policy':'strict-origin'})
def billing_counts(s):
 q=s.query(BillingInvoice).filter_by(status='review')
 pending=q.count();overdue=q.filter(BillingInvoice.submitted_at<=datetime.utcnow()-timedelta(hours=24)).count()
 month=business_today().replace(day=1)
 month_utc=datetime.combine(month,datetime.min.time())-timedelta(hours=7)
 approved=s.query(func.count(BillingInvoice.id),func.coalesce(func.sum(BillingInvoice.amount),0)).filter(BillingInvoice.status=='approved',BillingInvoice.reviewed_at>=month_utc).one()
 return dict(pending=pending,overdue=overdue,approved=approved[0],approved_amount=approved[1],
             awaiting=s.query(BillingInvoice).filter_by(status='awaiting_payment').count(),
             revision=s.query(BillingInvoice).filter_by(status='needs_revision').count())

def admin_billing_page(req,s,**ctx):
 admin_required(req)
 response=tpl.TemplateResponse('admin_billing.html',dict(request=req,counts=billing_counts(s),csrf=billing_token(req),
  cfg=billing_config(s),status_labels=bill.STATUS_LABELS,money=bill.money,ftime=bill.local_time,overdue=bill.due_review,
  email_enabled=bill.email_enabled(),email_provider=bill.email_provider(),plans=bill.PLANS,invoice_plan=bill.invoice_plan,notice=req.session.pop('billing_notice',''),**ctx))
 response.headers['Cache-Control']='private, no-store';return response

@app.get('/platform-admin/billing')
def admin_billing(req:Request,status:str='review',cycle:str='all',s=Depends(db)):
 admin_required(req)
 if status!='all' and status not in bill.STATUS_LABELS:raise HTTPException(400,'Status tidak valid')
 if cycle!='all' and cycle not in bill.PLANS:raise HTTPException(400,'Paket tidak valid')
 q=s.query(BillingInvoice)
 if status!='all':q=q.filter_by(status=status)
 if cycle!='all':q=q.filter_by(billing_cycle=cycle)
 orders=q.order_by(BillingInvoice.id.desc()).limit(100).all()
 return admin_billing_page(req,s,orders=orders,selected_status=status,selected_cycle=cycle)

@app.get('/platform-admin/billing/count')
def admin_billing_count(req:Request,s=Depends(db)):
 admin_required(req);counts=billing_counts(s)
 return JSONResponse(counts,headers={'Cache-Control':'private, no-store'})

@app.post('/platform-admin/billing/settings')
def admin_billing_settings(req:Request,csrf:str=Form(...),bank_name:str=Form(...),bank_number:str=Form(...),bank_holder:str=Form(...),notify_email:str=Form(...),s=Depends(db)):
 admin_required(req);admin_post_origin(req,csrf)
 try:
  values=dict(bank_name=bill.required_text(bank_name,'Nama bank',60),bank_number=bill.bank_number(bank_number),bank_holder=bill.required_text(bank_holder,'Nama pemilik rekening',180),notify_email=bill.email_address(notify_email))
 except ValueError as e:raise HTTPException(400,str(e))
 cfg=s.get(BillingSettings,1)
 if not cfg:cfg=BillingSettings(id=1,**values);s.add(cfg)
 else:
  for k,v in values.items():setattr(cfg,k,v)
 s.commit();billing_message(req,'Pengaturan rekening untuk invoice baru berhasil disimpan. Invoice lama tetap menggunakan rekening yang tercetak.')
 return go('/platform-admin/billing')

def admin_order(s,bid):
 order=s.get(BillingInvoice,bid)
 if not order:raise HTTPException(404,'Invoice tidak ditemukan')
 return order

@app.post('/platform-admin/billing/test-email')
def admin_billing_test_email(req:Request,csrf:str=Form(...),s=Depends(db)):
 admin_required(req);admin_post_origin(req,csrf)
 if not bill.email_enabled():
  billing_message(req,'Email belum dikonfigurasi. Tambahkan BILLING_RESEND_API_KEY dan BILLING_FROM_EMAIL di Railway.');return go('/platform-admin/billing')
 now=int(datetime.now().timestamp())
 previous=int(req.session.get('billing_email_test_at',0) or 0)
 if now-previous<60:raise HTTPException(429,'Tunggu 60 detik sebelum mencoba kembali.')
 req.session['billing_email_test_at']=now
 recipient=billing_config(s)['notify_email']
 status=bill.send_email(recipient,'Tes notifikasi Aciscounting','Jika email ini diterima, konfigurasi email Billing aktif. Notifikasi bukti pembayaran akan dikirim otomatis setelah bukti berhasil tersimpan.',None,'billing-test-'+secrets.token_hex(12))
 billing_message(req,('Email tes diterima penyedia untuk '+recipient+'. Periksa Inbox/Spam untuk memastikan email sampai.' if status=='sent' else 'Email tes gagal. Periksa konfigurasi Railway, API key, dan domain pengirim.'))
 return go('/platform-admin/billing')

@app.get('/platform-admin/billing/{bid}')
def admin_billing_detail(req:Request,bid:int,s=Depends(db)):
 admin_required(req);order=admin_order(s,bid)
 proofs=billing_proofs(s,bid);latest=proofs[0] if proofs else None
 duplicate=bool(latest and s.query(BillingInvoice.id).filter(BillingInvoice.id!=bid,BillingInvoice.verified_proof_hash==latest.sha256).first())
 emails=invoice_messages(s,bid)
 retryable=set()
 for e in emails:
  if e.status=='sent':continue
  if e.kind=='invoice' and order.status=='awaiting_payment':retryable.add(e.id)
  elif e.kind=='proof' and order.status=='review' and e.id==next((x.id for x in emails if x.kind=='proof'),None):retryable.add(e.id)
  elif e.kind=='review_result' and order.status!='review' and e.id==next((x.id for x in emails if x.kind=='review_result'),None):retryable.add(e.id)
 return admin_billing_page(req,s,order=order,billing_company=s.get(Company,order.company_id),proofs=proofs,latest=latest,duplicate=duplicate,emails=emails,retryable=retryable)

@app.get('/platform-admin/billing/{bid}/invoice.pdf')
def admin_invoice_pdf(req:Request,bid:int,s=Depends(db)):
 admin_required(req);order=admin_order(s,bid)
 return Response(bill.invoice_pdf(order),media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="{order.number}.pdf"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

@app.get('/platform-admin/billing/{bid}/proof/{pid}')
def admin_download_proof(req:Request,bid:int,pid:int,s=Depends(db)):
 admin_required(req);return proof_response(s,admin_order(s,bid),pid)

@app.post('/platform-admin/billing/{bid}/review')
def admin_billing_review(req:Request,bid:int,csrf:str=Form(...),decision:str=Form(...),proof_id:int=Form(...),
                         bank_reference:str=Form(''),confirmed:str=Form(''),review_note:str=Form(''),s=Depends(db)):
 admin_required(req);admin_post_origin(req,csrf)
 first=admin_order(s,bid);company=lock_company_ledger(s,first.company_id);order=invoice_owned(s,bid,first.company_id,True)
 if order.status=='approved' and decision=='approve':
  billing_message(req,'Invoice sudah disetujui sebelumnya. Masa PRO tidak ditambahkan lagi.');return go(billing_admin_link(order))
 if order.status!='review':raise HTTPException(409,'Invoice tidak sedang menunggu verifikasi.')
 latest=s.query(BillingProof).filter_by(invoice_id=bid).order_by(BillingProof.id.desc()).first()
 if not latest or latest.id!=proof_id:raise HTTPException(409,'Bukti pembayaran berubah. Muat ulang dan periksa bukti terbaru.')
 if decision=='approve':
  if confirmed!='yes':raise HTTPException(400,'Centang konfirmasi setelah mencocokkan bukti dengan mutasi rekening.')
  try:ref=bill.reference(bank_reference)
  except ValueError as e:raise HTTPException(400,str(e))
  if s.query(BillingInvoice.id).filter(BillingInvoice.id!=bid,or_(BillingInvoice.verified_reference==ref,BillingInvoice.verified_proof_hash==latest.sha256)).first():
   raise HTTPException(409,'Referensi mutasi atau file bukti sudah digunakan untuk invoice lain. Periksa bank; jangan aktifkan dua kali.')
  try:start,expiry=bill.subscription_period(company.plan,company.pro_until,business_today(),order.billing_cycle)
  except ValueError as e:raise HTTPException(400,str(e))
  company.plan='pro';company.pro_until=expiry.isoformat()
  order.status='approved';order.activation_start=start.isoformat();order.activation_end=expiry.isoformat()
  order.verified_reference=ref;order.verified_proof_hash=latest.sha256;order.review_note='Pembayaran diverifikasi administrator.'
  subject='PRO berhasil diaktifkan '+order.number
  body='Pembayaran '+order.number+' ('+bill.invoice_plan(order)['name']+') telah diverifikasi. Masa PRO ditambahkan '+order.activation_start+' s.d. '+order.activation_end+'.\n'+billing_url(billing_link(order))
 elif decision in ('revision','cancel'):
  try:reason=bill.required_text(review_note,'Alasan verifikasi',500)
  except ValueError as e:raise HTTPException(400,str(e))
  order.status='needs_revision' if decision=='revision' else 'cancelled';order.review_note=reason
  subject=('Perbaiki bukti pembayaran ' if decision=='revision' else 'Invoice dibatalkan ')+order.number
  body=subject+'\n'+reason+'\n'+billing_url(billing_link(order))
 else:raise HTTPException(400,'Keputusan verifikasi tidak valid.')
 order.reviewed_at=datetime.utcnow()
 eid=queue_billing_email(s,order,'review_result',order.email,subject,body)
 try:s.commit()
 except IntegrityError:
  s.rollback();raise HTTPException(409,'Referensi mutasi atau bukti sudah digunakan. Tidak ada masa PRO yang ditambahkan.')
 deliver_billing_email(s,eid);billing_message(req,'Verifikasi berhasil disimpan. '+('PRO aktif sampai '+order.activation_end+'.' if decision=='approve' else 'Status invoice telah diperbarui.'))
 return go(billing_admin_link(order))

@app.post('/platform-admin/billing/{bid}/email/{eid}/retry')
def admin_billing_email_retry(req:Request,bid:int,eid:int,csrf:str=Form(...),s=Depends(db)):
 admin_required(req);admin_post_origin(req,csrf);order=admin_order(s,bid)
 e=s.query(BillingEmail).filter_by(invoice_id=bid,id=eid).first()
 if not e:raise HTTPException(404,'Notifikasi tidak ditemukan')
 # Do not resend outdated invoice/proof or review status; initial send is optional.
 if e.status=='sent':raise HTTPException(409,'Email ini sudah dikirim.')
 if not bill.email_enabled():raise HTTPException(400,'Email otomatis belum dikonfigurasi.')
 if e.kind=='invoice' and order.status!='awaiting_payment' or e.kind=='proof' and order.status!='review':
  raise HTTPException(409,'Notifikasi lama tidak sesuai status invoice saat ini.')
 if e.kind=='proof' and e.id!=s.query(func.max(BillingEmail.id)).filter_by(invoice_id=bid,kind='proof').scalar():
  raise HTTPException(409,'Notifikasi bukti ini sudah tidak terbaru.')
 if e.kind=='review_result' and (order.status=='review' or e.id!=s.query(func.max(BillingEmail.id)).filter_by(invoice_id=bid,kind='review_result').scalar()):
  raise HTTPException(409,'Notifikasi hasil verifikasi ini sudah tidak terbaru.')
 deliver_billing_email(s,eid);billing_message(req,'Status pengiriman email: '+str(e.status)+'.');return go(billing_admin_link(order))


@app.get('/platform-admin/contacts')
def admin_contacts(req:Request,q:str='',status:str='all',s=Depends(db)):
 admin_required(req)
 q=q.strip()[:120]
 if status not in ('all','filled','missing'):raise HTTPException(400,'Filter kontak tidak valid.')
 companies={c.id:c for c in s.query(Company).all()}
 member_ids={r.user_id for r in s.query(MemberRole).all()}
 registered={uid:first for uid,first in s.query(UsageEvent.user_id,func.min(UsageEvent.created_at)).filter_by(action='register').group_by(UsageEvent.user_id)}
 rows=[];filled=0;total=0
 for u in s.query(User).order_by(User.id.desc()).all():
  total+=1
  company=companies.get(u.company_id);name=company.name if company else '—'
  phone=contact_phone(u.whatsapp)
  filled+=bool(phone)
  if (status=='filled' and not phone) or (status=='missing' and phone):continue
  if not contact_matches(q,u.name,u.email,name,phone):continue
  plan=subscription_info(company.plan,company.pro_until)['plan'] if company else '—'
  rows.append(dict(id=u.id,name=u.name,email=u.email,company=name,phone=phone,link=wa_link(phone),plan=plan,
   account_type='Anggota tim' if u.id in member_ids else 'Owner',registered=usage_time(registered.get(u.id)),suspended=u.suspended))
 response=tpl.TemplateResponse('admin_contacts.html',dict(request=req,rows=rows,q=q,status=status,total=total,filled=filled,
  csrf=billing_token(req),notice=req.session.pop('contacts_notice','')))
 response.headers['Cache-Control']='private, no-store';response.headers['Referrer-Policy']='strict-origin';return response

@app.post('/platform-admin/user/{uid}/whatsapp')
def admin_update_whatsapp(req:Request,uid:int,csrf:str=Form(...),whatsapp:str=Form(''),s=Depends(db)):
 admin_required(req);admin_post_origin(req,csrf)
 u=s.get(User,uid)
 if not u:raise HTTPException(404,'Pengguna tidak ditemukan')
 try:phone=bill.whatsapp(whatsapp)
 except ValueError:
  req.session['contacts_notice']='Nomor tidak valid. Gunakan 08..., 62..., atau +62...; nomor lama tidak diubah.'
  return go('/platform-admin/contacts')
 u.whatsapp=phone;s.commit()
 req.session['contacts_notice']='Nomor WhatsApp pengguna berhasil disimpan.'
 return go('/platform-admin/contacts')

@app.get('/platform-admin')
def platform_admin(req:Request,s=Depends(db)):return admin_html(req,s)
@app.post('/platform-admin/company/{cid}/pro')
def admin_activate_pro(req:Request,cid:int,billing_cycle:str=Form('annual'),csrf:str=Form(...),expected_state:str=Form(''),s=Depends(db)):
 admin_required(req);admin_post_origin(req,csrf)
 try:bill.plan_info(billing_cycle)
 except ValueError as e:raise HTTPException(400,str(e))
 c=lock_company_ledger(s,cid)
 pending=open_invoice(s,cid)
 if pending:
  billing_message(req,'Perusahaan masih memiliki invoice aktif. Verifikasi pembayaran pada invoice ini terlebih dahulu agar masa PRO tidak ditambahkan dua kali.')
  return go(billing_admin_link(pending))
 if expected_state and not hmac.compare_digest(expected_state.encode('utf-8'),activation_state(c).encode('utf-8')):
  req.session['admin_notice']='Paket perusahaan sudah berubah sejak halaman ini dibuka. Periksa tanggal PRO terbaru sebelum mengaktifkan lagi.'
  return go('/platform-admin')
 # Existing manual activation remains available for legacy/offline grants.
 try:_,expires=bill.subscription_period(c.plan,c.pro_until,business_today(),billing_cycle)
 except (ValueError,OverflowError):raise HTTPException(400,'Masa berlaku paket tidak valid. Hubungi dukungan sebelum menambahkan masa PRO.')
 c.plan='pro';c.pro_until=expires.isoformat();s.commit()
 req.session['admin_notice']=f'Berhasil mengaktifkan PRO {bill.plan_info(billing_cycle)["period"]} untuk {c.name}. Berlaku sampai {expires.strftime("%d/%m/%Y")} WIB.'
 return go('/platform-admin')
@app.post('/platform-admin/company/{cid}/free')
def admin_downgrade(req:Request,cid:int,csrf:str=Form(''),s=Depends(db)):
 admin_required(req);admin_post_origin(req,csrf)
 c=lock_company_ledger(s,cid)
 c.plan='free';c.pro_until='';s.commit();return go('/platform-admin')
@app.post('/platform-admin/user/{uid}/suspend')
def admin_suspend(req:Request,uid:int,csrf:str=Form(''),s=Depends(db)):
 admin_required(req);admin_post_origin(req,csrf)
 u=s.get(User,uid)
 if not u:raise HTTPException(404)
 u.suspended=not bool(u.suspended);s.commit();return go('/platform-admin')
@app.post('/platform-admin/user/{uid}/reset')
def admin_reset(req:Request,uid:int,csrf:str=Form(''),s=Depends(db)):
 admin_required(req);admin_post_origin(req,csrf)
 u=s.get(User,uid)
 if not u:raise HTTPException(404)
 temporary=secrets.token_urlsafe(16);u.password=ph.hash(temporary);u.must_change_password=True;s.commit()
 # Show once. Never write temporary passwords to audit logs.
 return admin_html(req,s,'Password sementara untuk '+u.email+': '+temporary+' — Salin sekarang. Pengguna wajib mengganti password saat login.')
