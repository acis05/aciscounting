"""Read-only analysis over existing tenant-scoped records; all arithmetic is Decimal."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json

Z=Decimal(0)
CENT=Decimal('0.01')
PNL={'income','contra_income','cogs','expense'}
CASH={'cash','bank'}
PARTY_KINDS={'receivable': {'sale','sale_receipt','sale_return','opening'},
             'payable': {'purchase','purchase_payment','purchase_return','opening'}}

def amount(v):
    x=Decimal(str(v if v is not None and v!='' else 0))
    if not x.is_finite():raise ValueError('Angka tidak valid')
    return x

def cents(v):
    return amount(v).quantize(CENT,rounding=ROUND_HALF_UP)

def obj(raw):
    try:
        data=json.loads(raw or '{}')
        return data if isinstance(data,dict) else {}
    except (TypeError,ValueError):return {}

def extra(m):return obj(m.extra)
def typ(m):return extra(m).get('type','') if m else ''
def syscode(m):return extra(m).get('system_code') or m.code
def label(m, fallback='Tidak diketahui'):
    return m.code+' — '+m.name if m else fallback

def doc_ref(d):
    return dict(doc_id=d.id,number=d.number,kind=d.kind,date=d.date) if d else {}

def invoice_lines(d):
    """Return posted invoice bases (before tax), using the posting allocation rule.
    Old payloads lacking allocations are reconstructed using the original algorithm.
    Raise on corrupted input rather than silently inventing zero-cost purchase data.
    """
    data=obj(d.payload)
    items=data.get('items')
    if not isinstance(items,list) or not items:raise ValueError('Rincian faktur kosong')
    parsed=[]
    for l in items:
        if not isinstance(l,dict):raise ValueError('Rincian faktur tidak valid')
        iid=int(l.get('item_id') or 0);q=amount(l.get('qty'));price=amount(l.get('price'))
        if not iid or q<=0 or price<0:raise ValueError('Barang, qty atau harga tidak valid')
        gross=cents(q*price);disc=cents(l.get('discount',0))
        if disc<0 or disc>gross:raise ValueError('Diskon tidak valid')
        parsed.append((l,iid,q,price,gross,gross-disc))
    discount=cents(data.get('invoice_discount',0))
    eligible=sum((v[5] for v in parsed),Z)
    if discount<0 or discount>eligible:raise ValueError('Diskon faktur tidak valid')
    rest=discount
    lines=[]
    for index,(l,iid,q,price,gross,base) in enumerate(parsed):
        allocation=Z
        if discount:
            allocation=rest if index==len(parsed)-1 else min(rest,cents(discount*base/eligible))
            rest-=allocation
            # Use reconstructed posted values if old field is absent. On modern
            # records use actual allocation (validated against per-line bounds).
            if l.get('posted_invoice_discount') is not None:
                stored=cents(l['posted_invoice_discount'])
                if stored!=allocation:raise ValueError('Alokasi diskon faktur tidak sesuai')
        if allocation<0 or allocation>base:raise ValueError('Alokasi diskon tidak valid')
        lines.append(dict(item_id=iid,qty=q,price=price,gross=gross,net=base-allocation,
                          warehouse_id=int(l.get('warehouse_id') or d.warehouse_id or 0),
                          tax=amount(l.get('tax_rate',0)),cost=l.get('posted_cost')))
    return lines

def price_intelligence(documents,items,suppliers,item_id,start,end,supplier_id=0,exclude_id=0):
    """Purchase observations aggregated per invoice/item, then weighted per supplier."""
    item_map={i.id:i for i in items};supplier_map={p.id:p for p in suppliers}
    rows=[];skipped=[]
    if item_id not in item_map:return dict(rows=[],suppliers=[],skipped=[],stats=None)
    for d in documents:
        if d.kind!='purchase' or d.status!='posted' or not start<=d.date<=end or d.id==exclude_id:continue
        if supplier_id and d.party_id!=supplier_id:continue
        # Avoid reporting incomplete unrelated invoices as skipped if item IDs
        # can reliably show that the requested item is absent.
        raw=obj(d.payload).get('items')
        if isinstance(raw,list):
            ids=[]
            try:ids=[int(l.get('item_id') or 0) for l in raw]
            except (TypeError,ValueError,AttributeError):pass
            if ids and item_id not in ids:continue
        try:lines=[l for l in invoice_lines(d) if l['item_id']==item_id]
        except (ValueError,TypeError,InvalidOperation,OverflowError) as e:
            skipped.append(dict(**doc_ref(d),reason=str(e)));continue
        if not lines:continue
        qty=sum((l['qty'] for l in lines),Z);gross=sum((l['gross'] for l in lines),Z);net=sum((l['net'] for l in lines),Z)
        pid=d.party_id if d.party_id in supplier_map else 0
        rows.append(dict(**doc_ref(d),supplier_id=pid,supplier=label(supplier_map.get(pid),'Tanpa pemasok'),
                         qty=qty,gross=gross,net=net,gross_unit=gross/qty,net_unit=net/qty))
    rows.sort(key=lambda r:(r['date'],r['doc_id']),reverse=True)
    groups=defaultdict(list)
    for r in rows:groups[r['supplier_id']].append(r)
    summaries=[]
    for pid,rs in groups.items():
        latest=rs[0];prev=rs[1] if len(rs)>1 else None
        qty=sum((r['qty'] for r in rs),Z)
        change=((latest['net_unit']-prev['net_unit'])/prev['net_unit']*100) if prev and prev['net_unit'] else None
        summaries.append(dict(supplier_id=pid,supplier=latest['supplier'],count=len(rs),qty=qty,
                              date=latest['date'],latest=latest['net_unit'],latest_gross=latest['gross_unit'],
                              low=min(r['net_unit'] for r in rs),high=max(r['net_unit'] for r in rs),
                              average=sum((r['net'] for r in rs),Z)/qty,change=change))
    summaries.sort(key=lambda r:(r['supplier_id']==0,r['latest'],r['supplier']))
    qty=sum((r['qty'] for r in rows),Z)
    stats=None
    if qty:
        known=[g for g in summaries if g['supplier_id']]
        best=min(known,key=lambda r:r['latest']) if known else None
        latest=rows[0]
        stats=dict(qty=qty,count=len(rows),supplier_count=len(known),latest=latest['net_unit'],
                   latest_gross=latest['gross_unit'],latest_date=latest['date'],latest_supplier=latest['supplier'],
                   low=min(r['net_unit'] for r in rows),high=max(r['net_unit'] for r in rows),
                   low_gross=min(r['gross_unit'] for r in rows),high_gross=max(r['gross_unit'] for r in rows),
                   average=sum((r['net'] for r in rows),Z)/qty,best=best)
    return dict(rows=rows,suppliers=summaries,skipped=skipped,stats=stats)

def smart_audit(accounts,items,warehouses,parties,documents,journals,stocks,links,start,end):
    """Flag deterministic conditions. Flags are indications, never audit opinions."""
    ac={a.id:a for a in accounts};im={a.id:a for a in items};wm={a.id:a for a in warehouses}
    pm={a.id:a for a in parties};docs={d.id:d for d in documents}
    rules=[
      ('duplicate','Faktur mirip / indikasi duplikat','warning','Faktur dengan tanggal, jenis, pihak, gudang, item, qty, harga, diskon, dan tarif pajak sama. Periksa apakah memang transaksi terpisah.'),
      ('loss','Penjualan di bawah HPP','warning','Pendapatan bersih baris barang sebelum PPN dibanding biaya yang benar-benar tercatat pada faktur. Jasa tidak dibandingkan.'),
      ('cost','Rincian faktur atau HPP tidak lengkap','warning','Faktur tidak bisa dihitung atau baris barang tidak memiliki HPP historis; tidak dianggap laba maupun rugi.'),
      ('stock','Stok akhir negatif','danger','Saldo kuantitas per barang dan gudang sejak awal data hingga tanggal akhir.'),
      ('cash','Saldo kas atau bank negatif','warning','Saldo debit minus kredit sampai tanggal akhir; saldo negatif bisa merupakan overdraft.'),
      ('journal','Jurnal tidak seimbang / tidak lengkap','danger','Jurnal per dokumen dalam periode, referensi akun/dokumen, dan keseimbangan jurnal kumulatif.'),
      ('party','Jurnal hutang / piutang tanpa pihak','warning','Relasi pihak dari jurnal atau dokumen historis harus sesuai jenis master.'),
      ('legacy','Transaksi lama belum tercatat','warning','Dokumen lama berstatus draft pada periode; belum masuk jurnal.'),
    ]
    groups={key:dict(key=key,title=title,severity=severity,description=description,rows=[]) for key,title,severity,description in rules}
    def add(key,description,detail='',value=None,d=None,**kw):
        groups[key]['rows'].append(dict(description=description,detail=detail,value=value,**doc_ref(d),**kw))
    in_period=[d for d in documents if start<=d.date<=end]
    fingerprints=defaultdict(list)
    posted=[d for d in in_period if d.status=='posted']
    for d in sorted(in_period,key=lambda x:(x.date,x.id)):
        if d.status!='posted':
            add('legacy',d.number,'Status: '+str(d.status),d=d);continue
        if d.kind not in ('sale','purchase'):continue
        try:ls=invoice_lines(d)
        except (ValueError,TypeError,InvalidOperation,OverflowError) as e:
            add('cost',d.number,str(e),d=d);continue
        signature=(d.kind,d.date,d.party_id, bool(obj(d.payload).get('pay_cash')),
                   tuple(sorted((l['item_id'],l['warehouse_id'],l['qty'],l['price'],l['gross']-l['net'],l['tax']) for l in ls)))
        fingerprints[signature].append(d)
        if d.kind=='sale':
            for l in ls:
                i=im.get(l['item_id']);name=label(i,'Barang #'+str(l['item_id']))
                if not i:
                    add('cost',name,'Master barang tidak ditemukan',d=d);continue
                if extra(i).get('type','goods')!='goods':continue
                try:
                    if l['cost'] is None or l['cost']=='':raise ValueError('HPP historis kosong')
                    cost=amount(l['cost'])
                    if cost<0:raise ValueError('HPP historis negatif')
                except (ValueError,TypeError,InvalidOperation) as e:
                    add('cost',name,str(e),d=d);continue
                if l['net']<cost:
                    add('loss',name,'Pendapatan bersih dibanding HPP',l['net']-cost,d,net=l['net'],cost=cost)
    for ds in fingerprints.values():
        if len(ds)>1:
            # One issue per possible duplicate group, with all candidate docs.
            add('duplicate',', '.join(d.number for d in ds),ds[0].date+' • '+str(len(ds))+' faktur',
                d=ds[0],references=[doc_ref(d) for d in ds])
    balances=defaultdict(lambda:Z);valued_stock_docs=set()
    for st in stocks:
        if st.date and st.date<=end:
            balances[(st.item_id,st.warehouse_id)]+=amount(st.qty)
            if amount(st.value):valued_stock_docs.add(st.doc_id)
    for (iid,wid),q in sorted(balances.items(),key=lambda p:(str(p[0][0]),str(p[0][1]))):
        if q<0:add('stock',label(im.get(iid),'Barang #'+str(iid)),label(wm.get(wid),'Gudang #'+str(wid)),qty=q)
    cash=defaultdict(lambda:Z);docj=defaultdict(list);all_net=Z
    for j in journals:
        if not j.date or j.date>end:continue
        dr=amount(j.debit);cr=amount(j.credit);diff=dr-cr
        all_net+=diff;docj[j.doc_id].append(j)
        a=ac.get(j.account_id);t=typ(a)
        if t in CASH:cash[j.account_id]+=diff
        if not start<=j.date<=end:continue
        d=docs.get(j.doc_id)
        if not a or not d:
            add('journal','Jurnal #'+str(j.id),'Referensi akun atau dokumen tidak ditemukan',diff,d)
        if dr<0 or cr<0 or (dr and cr):
            add('journal','Jurnal #'+str(j.id),'Debit/kredit negatif atau kedua sisi diisi',diff,d)
        if t in PARTY_KINDS:
            pid=links.get(j.id) if j.id in links else (d.party_id if d and d.kind in PARTY_KINDS[t] else None)
            p=pm.get(pid)
            if not p or p.kind!=('customer' if t=='receivable' else 'supplier'):
                add('party',label(a),'Relasi pelanggan/pemasok tidak valid; jurnal #'+str(j.id),cr-dr if t=='payable' else diff,d)
    for aid,v in sorted(cash.items()):
        if v<0:add('cash',label(ac[aid]),'Saldo akhir',v)
    ids_in_period={d.id for d in posted}
    for did,js in docj.items():
        if did not in ids_in_period and not any(start<=j.date<=end for j in js):continue
        v=sum((amount(j.debit)-amount(j.credit) for j in js),Z)
        if v:add('journal',docs[did].number if did in docs else 'Dokumen #'+str(did),'Selisih debit dan kredit per dokumen',v,docs.get(did))
    for d in posted:
        # Transfer and zero-valued stock adjustment can legitimately have no journal.
        if d.kind in ('sale','purchase','sale_receipt','purchase_payment','sale_return','purchase_return','cash_in','cash_out','bank_in','bank_out','journal') and not docj.get(d.id):
            try:zero_invoice=d.kind in ('sale','purchase','sale_return','purchase_return') and obj(d.payload).get('amount') is not None and amount(obj(d.payload).get('amount'))==0
            except (ValueError,InvalidOperation):zero_invoice=False
            # Even a discount-to-zero sale may have COGS; check stock line values.
            if zero_invoice and d.id not in valued_stock_docs:
                continue
            add('journal',d.number,'Dokumen tercatat tanpa jurnal',d=d)
    if all_net:add('journal','Jurnal kumulatif','Selisih debit dan kredit sampai tanggal akhir',all_net)
    result=list(groups.values())
    return dict(groups=result,findings=sum(len(g['rows']) for g in result),
                passed=sum(not g['rows'] for g in result),checks=len(result),
                posted=len(posted),journals=sum(1 for j in journals if j.date and start<=j.date<=end),
                has_data=bool(in_period or any(j.date and j.date<=end for j in journals) or any(st.date and st.date<=end for st in stocks)))

def cash_bridge(accounts,items,journals,start,end):
    """Exact accounting identity: cash movement = net P&L + signed credit-minus-
    debit movements on every non-cash balance-sheet account + reconciliation gap.
    Groups explain changes in balances, not necessarily individual cash payments.
    """
    ac={a.id:a for a in accounts}
    inventory_codes={'1200'}
    for i in items:
        e=extra(i)
        if e.get('type','goods')=='goods':inventory_codes.add(e.get('inventory_account') or '1200')
    categories=[
      ('receivables','Perubahan piutang','Piutang naik mengurangi kontribusi terhadap kas; piutang turun menambah.'),
      ('inventory','Perubahan persediaan','Persediaan naik mengurangi kontribusi terhadap kas; persediaan turun menambah.'),
      ('other_assets','Perubahan aset nonkas lainnya','Termasuk aset tetap, uang muka dan aset nonkas lain.'),
      ('contra_assets','Perubahan kontra aset','Contoh: akumulasi penyusutan; bukan penerimaan kas.'),
      ('payables','Perubahan hutang usaha','Hutang naik menambah kontribusi; hutang turun mengurangi.'),
      ('liabilities','Perubahan liabilitas lainnya','Contoh: pinjaman dan kewajiban pajak.'),
      ('equity','Perubahan ekuitas tercatat','Contoh: setoran modal, prive/dividen, jurnal penutupan.'),
      ('other','Akun belum terklasifikasi','Periksa tipe COA atau referensi akun yang tidak ditemukan.'),
    ]
    groups={k:dict(key=k,title=t,note=n,value=Z,accounts=[]) for k,t,n in categories}
    opening=Z;debit=Z;credit=Z;profit=Z
    period_totals=defaultdict(lambda:[Z,Z]);before=defaultdict(lambda:Z)
    for j in journals:
        if not j.date or j.date>end:continue
        dr=amount(j.debit);cr=amount(j.credit);t=typ(ac.get(j.account_id))
        if j.date<start:
            before[j.account_id]+=dr-cr
            if t in CASH:opening+=dr-cr
            continue
        period_totals[j.account_id][0]+=dr;period_totals[j.account_id][1]+=cr
        if t in CASH:debit+=dr;credit+=cr
    profit_rows=[];cash_rows=[]
    has_data=bool(period_totals)
    for aid in sorted(set(period_totals)|{a for a in before if typ(ac.get(a)) in CASH},key=lambda a:label(ac.get(a),'Akun #'+str(a))):
        a=ac.get(aid);t=typ(a);dr,cr=period_totals[aid];delta=dr-cr
        row=dict(name=label(a,'Akun #'+str(aid)),account_id=aid if a else 0,debit=dr,credit=cr,opening=before[aid],closing=before[aid]+delta,value=-delta)
        if t in CASH:
            cash_rows.append(dict(row,value=delta));continue
        if t in PNL:
            profit-=delta
            if dr or cr:profit_rows.append(row)
            continue
        if t=='receivable':key='receivables'
        elif t=='asset':key='inventory' if a and (a.code in inventory_codes or syscode(a) in inventory_codes) else 'other_assets'
        elif t=='contra_asset':key='contra_assets'
        elif t=='payable':key='payables'
        elif t=='liability':key='liabilities'
        elif t=='equity':key='equity'
        else:key='other'
        if dr or cr:
            groups[key]['value']-=delta;groups[key]['accounts'].append(row)
    actual=debit-credit
    adjustments=sum((g['value'] for g in groups.values()),Z)
    explained=profit+adjustments
    return dict(opening=opening,debit=debit,credit=credit,change=actual,closing=opening+actual,
                profit=profit,profit_rows=profit_rows,groups=list(groups.values()),adjustments=adjustments,
                explained=explained,gap=actual-explained,cash_rows=cash_rows,has_data=has_data)
