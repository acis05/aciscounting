"""Read-only dashboard presentation; journal values remain the source of truth."""
from datetime import date, timedelta
from decimal import Decimal
from collections import defaultdict
import re

MONTHS = ['Jan','Feb','Mar','Apr','Mei','Jun','Jul','Agu','Sep','Okt','Nov','Des']
ZERO = Decimal(0)

def month_shift(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)

def selected_month(period, today):
    if isinstance(period, str) and re.fullmatch(r'\d{4}-\d{2}', period):
        try:
            d = date.fromisoformat(period + '-01')
            if date(1901, 1, 1) <= d <= today:
                return d
        except ValueError:
            pass
    return today.replace(day=1)

def dashboard_metrics(journals, account_type, period, today):
    start = selected_month(period, today)
    end = min(today, month_shift(start, 1) - timedelta(days=1))
    prev = month_shift(start, -1)
    totals = defaultdict(lambda: ZERO)
    cash_balance = receivable = ZERO
    for j in journals:
        if not j.date or j.date > end.isoformat():
            continue
        kind = account_type(j)
        value = Decimal(j.credit or 0) - Decimal(j.debit or 0)
        month = j.date[:7]
        if kind in ('income','contra_income'):
            totals[month, 'sales'] += value
            totals[month, 'profit'] += value
        elif kind in ('expense','cogs'):
            totals[month, 'profit'] += value
        if kind in ('cash','bank'):
            cash_balance -= value
        elif kind == 'receivable':
            receivable -= value
    key=start.strftime('%Y-%m')
    old=prev.strftime('%Y-%m')
    # Compare full prior calendar month for flows, as-of prior month end for balances.
    # Cash and AR use previous month end rather than begin-of-month amounts.
    old_cash=old_receivable=ZERO
    for j in journals:
        if not j.date or j.date >= start.isoformat(): continue
        kind=account_type(j)
        value=Decimal(j.debit or 0)-Decimal(j.credit or 0)
        if kind in ('cash','bank'): old_cash+=value
        elif kind=='receivable': old_receivable+=value
    cards=[]
    for label, icon, value, previous, note in (
        ('Penjualan Bersih','chart',totals[key,'sales'],totals[old,'sales'],'Pendapatan bersih periode'),
        ('Laba Bersih','trend',totals[key,'profit'],totals[old,'profit'],'Pendapatan dikurangi HPP & beban'),
        ('Saldo Kas & Bank','wallet',cash_balance,old_cash,'Saldo hingga akhir periode'),
        ('Piutang Usaha','users',receivable,old_receivable,'Saldo hingga akhir periode')):
        change = (value-previous)/abs(previous)*100 if previous else None
        cards.append(dict(label=label, icon=icon, value=value, change=change, note=note))
    chart=[]
    for n in range(-5,1):
        d=month_shift(start,n)
        chart.append(dict(label=MONTHS[d.month-1],year=d.year,value=totals[d.strftime('%Y-%m'),'sales']))
    peak=max((abs(x['value']) for x in chart),default=ZERO) or Decimal(1)
    for x in chart: x['percent']=float(abs(x['value'])/peak*100)
    return dict(period=key,end=end.isoformat(),cards=cards,chart=chart,has_negative=any(x['value']<0 for x in chart),has_positive=any(x['value']>0 for x in chart),period_label=MONTHS[start.month-1]+' '+str(start.year))

def document_url(doc):
    kind={'bank_in':'cash_in','bank_out':'cash_out'}.get(doc.kind,doc.kind)
    return f'/documents/{kind}?view=list#doc-{doc.id}'
