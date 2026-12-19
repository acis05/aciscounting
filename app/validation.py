"""Shared transaction validation and import helpers (v2.4)."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

COA_LABELS = {
    'cash': 'Kas', 'bank': 'Bank', 'receivable': 'Piutang Usaha',
    'payable': 'Hutang Usaha', 'asset': 'Aset', 'contra_asset': 'Kontra Aset',
    'liability': 'Liabilitas', 'equity': 'Ekuitas', 'income': 'Pendapatan',
    'contra_income': 'Kontra Pendapatan / Retur Penjualan',
    'cogs': 'Harga Pokok Penjualan (HPP)', 'expense': 'Beban',
}

def iso_date(value):
    """Accept ISO or Indonesian day-first input; always store YYYY-MM-DD."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    value = str(value or '').strip()
    if re.fullmatch(r'\d{4}-\d{1,2}-\d{1,2}', value):
        y, m, d = map(int, value.split('-'))
    elif re.fullmatch(r'\d{1,2}[/.-]\d{1,2}[/.-]\d{4}', value):
        d, m, y = map(int, re.split(r'[/.-]', value))
    else:
        raise ValueError('Gunakan DD/MM/YYYY atau YYYY-MM-DD')
    return date(y, m, d).isoformat()

def numeric(value, places=2):
    try:
        n = Decimal(str(value if value is not None and value != '' else 0))
        if not n.is_finite():
            raise ValueError()
        n = n.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        if abs(n) >= Decimal(10) ** (18-places):
            raise ValueError()
        return n
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('Angka tidak valid atau terlalu besar') from None

def line_warehouse(line, doc_warehouse=0):
    """Old payloads use the document warehouse; new payloads may override per line."""
    return int(line.get('warehouse_id') or 0) or int(doc_warehouse or 0)

def format_quantity(value):
    """Indonesian qty display, no grouping or insignificant decimal zeros."""
    try:
        n=Decimal(str(value if value is not None and value!='' else 0))
        if not n.is_finite():raise ValueError()
        if not n:return '0'
        text=format(n,'f')
        if '.' in text:text=text.rstrip('0').rstrip('.')
        return text.replace('.',',')
    except (InvalidOperation, ValueError, TypeError):
        return str(value)
