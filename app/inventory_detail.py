"""Inventory movement detail from the recorded stock ledger, not invoice prices."""
from decimal import Decimal
from collections import defaultdict
import io
from xml.sax.saxutils import escape
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.pagesizes import landscape, A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from fastapi.responses import StreamingResponse
from app.validation import format_quantity

ZERO = Decimal(0)
TITLES = {'stock_detail': 'Rincian Mutasi Stok', 'valuation_detail': 'Rincian Valuasi Persediaan'}

def inventory_detail(stocks, items, warehouses, documents, start, end, valuation=False):
    # Stock ledger stores signed movements, historical average valuation and
    # warehouse. Valuation is consolidated across warehouses.
    by_key = defaultdict(list)
    for st in stocks:
        if st.item_id not in items or st.date > end:
            continue
        by_key[(st.item_id, None if valuation else st.warehouse_id)].append(st)
    result = []
    for (iid, wid), movements in sorted(by_key.items(), key=lambda kv: (items[kv[0][0]].code, kv[0][1] or 0)):
        movements.sort(key=lambda st: (st.date, 0 if getattr(documents.get(st.doc_id), 'kind', '') == 'opening' else 1, st.doc_id, st.id))
        qty = value = ZERO
        rows = []
        for st in movements:
            q, v = Decimal(str(st.qty or 0)), Decimal(str(st.value or 0))
            if st.date < start:
                qty += q; value += v
                continue
            if not rows:
                rows.append(dict(date='', doc='Saldo awal', warehouse='', iq=None, oq=None, iv=None, ov=None, qty=qty, value=value))
            qty += q; value += v
            doc = documents.get(st.doc_id)
            rows.append(dict(date=st.date, doc=doc.number if doc else 'Dokumen lama',
                             warehouse=getattr(warehouses.get(st.warehouse_id), 'name', 'Gudang lama'),
                             iq=q if q>0 else ZERO, oq=-q if q<0 else ZERO,
                             iv=v if q>0 or (not q and v>=0) else ZERO,
                             ov=-v if q<0 or (not q and v<0) else ZERO,
                             qty=qty, value=value))
        if not rows:
            rows.append(dict(date='', doc='Saldo awal', warehouse='', iq=None, oq=None, iv=None, ov=None, qty=qty, value=value))
        rows.append(dict(date='', doc='Saldo akhir', warehouse='', iq=sum((r['iq'] or ZERO for r in rows),ZERO), oq=sum((r['oq'] or ZERO for r in rows),ZERO), iv=sum((r['iv'] or ZERO for r in rows),ZERO), ov=sum((r['ov'] or ZERO for r in rows),ZERO), qty=qty, value=value))
        result.append(dict(code=items[iid].code, name=items[iid].name,
                           warehouse=getattr(warehouses.get(wid),'name','Gudang lama') if wid else '', rows=rows))
    return result

def export_detail(name, company, period, groups, fmt):
    val=name=='valuation_detail'
    heads=['Kode','Barang','Tanggal','Dokumen','Gudang','Qty masuk','Qty keluar','Qty saldo']
    keys=['date','doc','warehouse','iq','oq','qty']
    if val:
        heads+=['Nilai masuk','Nilai keluar','Nilai saldo']
        keys+=['iv','ov','value']
    data=[[g['code'],g['name'],*[r[k] if k!='warehouse' else r[k] or g['warehouse'] for k in keys]] for g in groups for r in g['rows']]
    out=io.BytesIO()
    if fmt=='xlsx':
        wb=Workbook(); ws=wb.active;ws.title='Rincian'
        ws.append([company,TITLES[name],period]);ws.append(heads)
        for c in ws[1]:c.data_type='s'
        for r in data:ws.append(r)
        for c in ws[2]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='17654F')
        for row in ws.iter_rows(min_row=3):
            for c in row:
                if c.column>=6 and c.value is not None:
                    c.number_format='0.####' if c.column<=8 else '#,##0.00'
                if c.column<=5 and isinstance(c.value,str):c.data_type='s'
        for i,w in enumerate([15,30,15,22,22,15,15,15,20,20,20][:len(heads)],1):ws.column_dimensions[get_column_letter(i)].width=w
        ws.freeze_panes='F3';ws.auto_filter.ref=f'A2:{get_column_letter(len(heads))}{ws.max_row}'
        wb.save(out); mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    else:
        styles=getSampleStyleSheet(); style=styles['BodyText'];style.fontSize=7;style.leading=9
        def p(v):return Paragraph(escape(str(v or '')),style)
        def f(v,i):
            if v is None:return ''
            if i>=8:return f'{v:,.2f}'.replace(',','_').replace('.',',').replace('_','.')
            if i>=5:return format_quantity(v)
            return p(v)
        story=[Paragraph(escape(company),styles['Heading2']),Paragraph(TITLES[name],styles['Heading1']),Paragraph(escape(period),styles['Normal']),Spacer(1,10)]
        widths=([48,92,58,83,70,54,54,54,80,80,80] if val else [62,155,70,125,105,75,75,75])
        table=Table([[p(h) for h in heads]]+[[f(v,i) for i,v in enumerate(r)] for r in data],colWidths=widths,repeatRows=1)
        table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DCECE6')),('VALIGN',(0,0),(-1,-1),'TOP'),('FONTSIZE',(0,0),(-1,-1),7),('ALIGN',(5,1),(-1,-1),'RIGHT'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F2F7F5')]),('LINEBELOW',(0,0),(-1,0),.5,colors.grey)]))
        story.append(table)
        SimpleDocTemplate(out,pagesize=landscape(A4),leftMargin=22,rightMargin=22,topMargin=25,bottomMargin=25).build(story)
        mime='application/pdf'
    out.seek(0)
    return StreamingResponse(out,media_type=mime,headers={'Content-Disposition':f'attachment; filename="{name}.{fmt}"'})
