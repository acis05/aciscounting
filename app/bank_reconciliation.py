"""Statement import and conservative matching against posted bank documents."""
import io, hashlib, json, zipfile
from collections import defaultdict
from datetime import date
from decimal import Decimal
from openpyxl import Workbook, load_workbook
from app.validation import numeric, iso_date

HEADERS=['Tanggal','Keterangan','Referensi','Masuk','Keluar']
MAX_BYTES=2*1024*1024
MAX_ROWS=1000
ZERO=Decimal(0)

def template_bytes():
    wb=Workbook();ws=wb.active;ws.title='Mutasi Bank';ws.append(HEADERS)
    for c in ws[1]:c.font=__import__('openpyxl').styles.Font(bold=True)
    for col in ('A','B','C','D','E'):ws.column_dimensions[col].width=25
    ws.freeze_panes='A2'
    guide=wb.create_sheet('Petunjuk')
    for line in ['Gunakan satu rekening bank per file.','Salin tanggal, keterangan, referensi opsional, uang masuk atau keluar dari rekening koran.','Isi nominal pada satu kolom saja, sebagai angka Excel positif.','Maksimal 1000 baris dan 2 MB; tidak ada contoh transaksi untuk dihapus.','Jangan impor ulang periode yang telah diimpor. Rekonsiliasi tidak membuat jurnal.']:guide.append([line])
    out=io.BytesIO();wb.save(out);return out.getvalue()

def read_statement(raw):
    if not raw or len(raw)>MAX_BYTES:raise ValueError('Ukuran Excel maksimal 2 MB')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(x.file_size for x in z.infolist())>20*1024*1024:raise ValueError('Isi Excel terlalu besar')
        wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
    except Exception as exc:raise ValueError('File harus berupa template XLSX yang valid') from exc
    try:
        ws=wb.active
        rows=ws.iter_rows(min_col=1,max_col=5,values_only=True)
        if list(next(rows,()))!=HEADERS:raise ValueError('Kolom Excel tidak sesuai template')
        result=[]
        for i,r in enumerate(rows,2):
            if i>MAX_ROWS+1:raise ValueError('Maksimal 1000 baris per file')
            if not any(v is not None and v!='' for v in r):continue
            try:
                dt=iso_date(r[0]); desc=str(r[1] or '').strip()[:300]; ref=str(r[2] or '').strip()[:120]
                incoming,outgoing=numeric(r[3]),numeric(r[4])
                if incoming<0 or outgoing<0 or bool(incoming)==bool(outgoing):raise ValueError('Isi hanya Masuk atau Keluar dengan nominal positif')
            except ValueError as exc:raise ValueError(f'Baris {i}: {exc}') from exc
            result.append(dict(date=dt,description=desc,reference=ref,amount=incoming-outgoing))
        if not result:raise ValueError('Excel belum berisi mutasi bank')
        return result
    finally:wb.close()

def statement_digest(rows):
    canonical=sorted((r['date'],r['description'],r['reference'],str(r['amount'])) for r in rows)
    return hashlib.sha256(json.dumps(canonical,ensure_ascii=False).encode()).hexdigest()

def book_entries(journals, documents):
    grouped=defaultdict(lambda:ZERO)
    for j in journals:
        grouped[j.doc_id]+=Decimal(str(j.debit or 0))-Decimal(str(j.credit or 0))
    entries={}
    for did,amount in grouped.items():
        d=documents.get(did)
        if not d or d.status!='posted' or d.kind=='opening' or not amount:continue
        sig=hashlib.sha256(json.dumps([did,d.number,d.date,str(amount.quantize(Decimal('.01'))),str(d.created_at)]).encode()).hexdigest()
        entries[did]=dict(id=did,date=d.date,number=d.number,memo=d.memo or '',amount=amount,signature=sig)
    return entries

def match_candidates(row, entries, occupied):
    day=date.fromisoformat(row.date)
    return sorted([e for e in entries.values() if e['id'] not in occupied and e['amount']==row.amount and abs((date.fromisoformat(e['date'])-day).days)<=3],
                  key=lambda e:(abs((date.fromisoformat(e['date'])-day).days),e['date'],e['id']))
