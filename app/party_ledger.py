"""Per-counterparty AP/AR ledger; the sum includes unassigned legacy journals."""
from decimal import Decimal
from collections import defaultdict

ZERO=Decimal('0')
LEGACY_KINDS={
    'receivable': {'sale','sale_receipt','sale_return','opening'},
    'payable': {'purchase','purchase_payment','purchase_return','opening'},
}

def party_ledger(typ,accounts,parties,journals,documents,links,start,end):
    ac={a.id:a for a in accounts}
    party={p.id:p for p in parties}
    docs={d.id:d for d in documents}
    label='pelanggan' if typ=='receivable' else 'pemasok'
    def empty(pid):
        p=party.get(pid)
        return dict(party_id=pid,code=p.code if p else '—',
                    name=p.name if p else 'Tanpa '+label,
                    opening=ZERO,debit=ZERO,credit=ZERO,balance=ZERO,rows=[])
    groups={}
    for j in sorted(journals,key=lambda j:(j.date,j.id)):
        if j.account_id not in ac or j.date>end:continue
        d=docs.get(j.doc_id)
        # JournalParty is authoritative, including manual journal lines. Fall back
        # only for old typed documents with an appropriate master party.
        if j.id in links:
            pid=links[j.id] if links[j.id] in party else 0
        else:
            pid=d.party_id if d and d.kind in LEGACY_KINDS[typ] and d.party_id in party else 0
        g=groups.setdefault(pid,empty(pid))
        dr=Decimal(str(j.debit or 0));cr=Decimal(str(j.credit or 0))
        delta=dr-cr if typ=='receivable' else cr-dr
        g['balance']+=delta
        if j.date<start:
            g['opening']+=delta
            continue
        g['debit']+=dr;g['credit']+=cr
        a=ac[j.account_id]
        g['rows'].append(dict(date=j.date,doc=d.number if d else '—',
                              account=a.code+' — '+a.name,memo=j.memo or '',
                              debit=dr,credit=cr,balance=g['balance']))
    result=sorted((g for g in groups.values() if g['opening'] or g['rows'] or g['balance']),
                  key=lambda g:(g['party_id']==0,g['name'].casefold(),g['code'],g['party_id']))
    totals={k:sum((g[k] for g in result),ZERO) for k in ('opening','debit','credit','balance')}
    return result,totals

def party_export_rows(groups,totals):
    rows=[]
    for g in groups:
        label=g['code']+' · '+g['name']
        rows.append({'kind':'section','label':label})
        rows.append({'kind':'ledger','label':'Saldo awal','balance':g['opening']})
        for r in g['rows']:
            rows.append({'kind':'ledger','date':r['date'],'doc':r['doc'],
                         'label':r['account']+(' / '+r['memo'] if r['memo'] else ''),
                         'debit':r['debit'],'credit':r['credit'],'balance':r['balance']})
        rows.append({'kind':'ledger_total','label':'Saldo akhir '+g['name'],'debit':g['debit'],'credit':g['credit'],'balance':g['balance']})
    rows.append({'kind':'ledger_total','label':'TOTAL SELURUH PIHAK','debit':totals['debit'],'credit':totals['credit'],'balance':totals['balance']})
    return rows
