"""Presentation and anonymous-to-content usage milestones; no ledger writes here."""
SIMPLE_PATHS = frozenset({
 'masters/customer','masters/supplier','masters/item','masters/warehouse',
 'documents/cash_in','documents/cash_out','documents/sale','documents/sale_receipt',
 'documents/purchase','documents/purchase_payment','reports/stock','reports/stock_detail',
 'reports/profit','reports/balance','reports/receivables','reports/payables','reports/bank',
 'settings/plan','settings/upgrade','settings/cutoff',
})
TASKS = {'cash_in':'Catat pemasukan','cash_out':'Catat pengeluaran','sale':'Buat faktur penjualan'}
# Fixed identifiers only. No names, notes, URLs, input values, or amounts.
MODULE_CODES = {
 'dashboard':'dashboard','easy-start':'welcome','easy-start/demo':'demo',
 'easy-start/transaction':'quick','easy-start/success':'success',
 'transactions':'transactions','settings/cutoff':'cutoff','settings/plan':'plan',
 'settings/upgrade':'upgrade','settings/experience':'mode',
}
LABELS = dict(dashboard='Dashboard',welcome='Panduan mulai',demo='Demo contoh',quick='Transaksi cepat',
 success='Transaksi berhasil',transactions='Semua transaksi',cutoff='Tanggal mulai',plan='Paket',
 upgrade='Upgrade',mode='Mode tampilan')
def module_map(modules):
 mapping=dict(MODULE_CODES);labels=dict(LABELS)
 for key,(_,label,_) in modules.items():
  if key.startswith(('documents/','masters/','reports/')):
   code={'documents':'d','masters':'m','reports':'r'}[key.split('/')[0]]+'_'+key.split('/')[1]
   mapping[key]=code;labels[code]=label
 return mapping,labels

def classify_error(status, detail):
 if status==409:return 'duplicate'
 if status==403:return 'quota' if str(detail).startswith(('Batas FREE','Kuota FREE','Batas PRO')) else 'access'
 text=str(detail).lower()
 if 'stok' in text and ('kurang' in text or 'tidak cukup' in text or 'negatif' in text):return 'stock'
 if 'periode' in text and 'kunci' in text:return 'locked'
 if 'tanggal' in text:return 'date'
 if status>=500:return 'server'
 return 'validation'
ERROR_LABELS={'duplicate':'Nomor/kode duplikat','quota':'Batas paket','access':'Hak akses','stock':'Stok tidak cukup',
 'locked':'Periode terkunci','date':'Tanggal tidak valid','server':'Gangguan server','validation':'Data belum valid'}
def event_label(action, labels):
 parts=action.split(':')
 if len(parts)==2 and parts[0] in ('view','start','saved','device','choice'):
  name={'view':'Halaman terbuka','start':'Mulai mengisi','saved':'Transaksi tersimpan','device':'Perangkat','choice':'Pilihan panduan'}[parts[0]]
  return name+' — '+labels.get(parts[1],{**TASKS,'mobile':'HP/tablet','desktop':'Desktop','android':'Android WebView','skip':'Lewati','simple':'Mode Simpel','complete':'Mode Lengkap'}.get(parts[1],parts[1]))
 if len(parts)==3 and parts[0]=='error':return 'Kendala — '+labels.get(parts[1],parts[1])+': '+ERROR_LABELS.get(parts[2],'Validasi')
 return {'login_return':'Login kembali','register':'Pendaftaran','login':'Login/sesi pendaftaran','report':'Laporan dibuka'}.get(action,action)
