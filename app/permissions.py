"""Per-module role policy, with backwards-compatible fallback to v2.4 rules.

An action requires the module's View permission. Existing group-level rules
are consulted only if that module/action has no new explicit rule.
"""
from datetime import date, datetime, timezone, timedelta

APP_VERSION = '3.8.0'
PRO_PRICE_IDR = 388000
PRO_MONTHLY_PRICE_IDR = 49000
PRO_PRICE_LABEL = 'Rp'+f'{PRO_PRICE_IDR:,}'.replace(',','.')
PRO_MONTHLY_PRICE_LABEL = 'Rp'+f'{PRO_MONTHLY_PRICE_IDR:,}'.replace(',','.')
ROLES = {
    'admin': 'Admin', 'accounting': 'Akuntansi', 'sales': 'Penjualan',
    'purchasing': 'Pembelian', 'viewer': 'Viewer',
}
ACTIONS = {'view': 'Lihat', 'create': 'Tambah', 'edit': 'Edit', 'delete': 'Hapus'}
CRUD = ('view','create','edit','delete')
TRANSACTION = CRUD
VIEW = ('view',)
CHANGE = ('view','edit')

# key -> (group, visible label, supported actions)
MODULES = {}
def add(group, actions, entries):
    for key, label in entries:
        MODULES[key] = (group, label, actions)

add('Ringkasan', VIEW, [('dashboard','Dashboard'),('transactions','Semua Transaksi')])
add('Master Data', CRUD, [('masters/coa','COA'),('masters/customer','Pelanggan'),
    ('masters/supplier','Pemasok'),('masters/item','Barang & Jasa'),('masters/warehouse','Gudang'),
    ('masters/unit','Satuan'),('masters/salesman','Salesman')])
add('Kas & Bank', TRANSACTION, [('documents/cash_in','Kas/Bank Masuk'),('documents/cash_out','Kas/Bank Keluar')])
add('Penjualan', TRANSACTION, [('documents/sale','Faktur Penjualan'),('documents/sale_receipt','Penerimaan Penjualan'),
    ('documents/sale_return','Retur Penjualan')])
add('Pembelian', TRANSACTION, [('documents/purchase','Faktur Pembelian'),('documents/purchase_payment','Pembayaran Pembelian'),
    ('documents/purchase_return','Retur Pembelian')])
add('Persediaan', TRANSACTION, [('documents/transfer','Transfer Gudang'),('documents/adjust','Penyesuaian Persediaan')])
add('Akuntansi', TRANSACTION, [('documents/journal','Jurnal Umum')])
add('Laporan', VIEW, [('reports/journals','Semua Jurnal'),('reports/profit','Laba Rugi'),
    ('reports/balance','Neraca'),('reports/cashflow','Arus Kas'),('reports/ledger','Buku Besar'),
    ('subledger','Buku Besar Pembantu'),('reports/trial','Neraca Saldo'),('reports/receivables','Buku Piutang'),
    ('reports/payables','Buku Hutang'),('reports/stock','Mutasi Stok Barang'),('reports/valuation','Valuasi Persediaan'),
    ('reports/bank','Buku Kas Bank'),('reports/stock_detail','Rincian Mutasi Stok'),('reports/valuation_detail','Rincian Valuasi Persediaan')])
add('Kas & Bank', CRUD, [('reports/bank_reconciliation','Smart Bank Reconciliation')])
ANALYTICS_DEFAULT_ROLES = {
    'reports/bank_reconciliation': {'admin','accounting'},
    'reports/smart_audit': {'admin','accounting'},
    'reports/price_intelligence': {'admin','accounting','purchasing'},
    'reports/cash_explanation': {'admin','accounting'},
}
add('Analisis Bisnis', VIEW, [('reports/smart_audit','Smart Audit'),
    ('reports/price_intelligence','Acis Price Intelligence'),
    ('reports/cash_explanation','Ke Mana Uang Saya?')])
add('Pengaturan', CHANGE, [('print-design','Desain Cetakan'),('settings-page','Pengaturan Tema'),
    ('settings/cutoff','Tanggal Mulai Pakai')])
# Only owner can modify membership/permissions; info is always visible.
add('Pengaturan', VIEW, [('access','Hak Akses'),('audit-trail','Audit Trail'),('settings/upgrade','Upgrade ke PRO'),
    ('settings/plan','Informasi Paket & Versi')])

OWNER_ACTIONS = {'access': ('create','edit')}
DEFAULTS = {
    'admin': {'read','write'}, 'accounting': {'read','write'},
    'sales': {'read','write'}, 'purchasing': {'read','write'}, 'viewer': {'read'},
}

def doc_module(kind):
    # These historical endpoints appear in the combined Kas/Bank lists.
    return 'documents/' + {'bank_in':'cash_in','bank_out':'cash_out'}.get(kind,kind)

def normalize_module(module):
    if module.startswith('documents/'):
        return doc_module(module.split('/',1)[1])
    return module

def legacy_key(module, action):
    old_action={'view':'read','create':'write','edit':'write','delete':'write'}[action]
    if module.startswith('masters/'):return 'masters',old_action
    if module.startswith('documents/'):return 'documents',old_action
    if module=='transactions':return 'documents','read'
    if module=='reports/bank_reconciliation':return 'reports','read' if action=='view' else 'documents','write'
    if module.startswith('reports/') or module in ('subledger','dashboard'):return 'reports','read'
    if module=='print-design':return 'print','manage'
    if module=='audit-trail':return 'audit','manage'
    if module=='access':return 'access','manage'
    if module=='settings/cutoff':return 'settings','manage'
    if module=='settings-page':return 'settings','read' if action=='view' else 'manage'
    return None

def is_allowed(role, stored, module, action='view'):
    """stored maps (module, action) -> bool for *one role*."""
    module=normalize_module(module)
    spec=MODULES.get(module)
    if not spec:return False
    if action not in spec[2]:
        return role=='owner' and action in OWNER_ACTIONS.get(module,())
    if role=='owner':return True
    if module=='settings/plan':return action=='view'
    if role not in ROLES:return False

    def raw(a):
        key=(module,a)
        if key in stored:return bool(stored[key])
        if module in ANALYTICS_DEFAULT_ROLES and role not in ANALYTICS_DEFAULT_ROLES[module]:return False
        old=legacy_key(module,a)
        if old is None:return a=='view'
        if old in stored:return bool(stored[old])
        return old[1] in DEFAULTS[role]

    return raw('view') and (action=='view' or raw(action))

def role_matrix(role, stored):
    """Effective permissions, including inherited defaults, for checkbox rendering."""
    return {(module,action):is_allowed(role,stored,module,action)
            for module,(_,_,actions) in MODULES.items() for action in actions}

def matrix_from_form(form):
    """Only supported actions can be granted; unchecked View disables all writes."""
    result={}
    for module,(_,_,actions) in MODULES.items():
        if module=='settings/plan':continue
        view=f'{module}_view' in form
        for action in actions:
            result[(module,action)]=view and f'{module}_{action}' in form
    return result

def business_today():
    return datetime.now(timezone(timedelta(hours=7))).date()

def subscription_info(plan, pro_until, today=None):
    """Expiry is inclusive, just like the existing entitlement check."""
    today=today or business_today()
    expires=None
    if plan=='pro' and pro_until:
        try:expires=date.fromisoformat(pro_until)
        except (ValueError, TypeError):pass
    active=bool(expires and expires>=today)
    status='active' if active else ('expired' if expires else ('invalid' if plan=='pro' else 'free'))
    return {'plan':'PRO' if active else 'FREE','status':status,
            'expires':expires.strftime('%d/%m/%Y') if expires else None,
            'days_left':(expires-today).days+1 if active else 0,
            'version':APP_VERSION}
