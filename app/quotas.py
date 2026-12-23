"""Subscription capacity policy (no database access).

Document quotas count existing documents, not line items, journals or stock
movements. Opening balances initialize master data and are not operational
transactions. Limits use the transaction date's calendar month.
"""
FREE_LIMITS = {'item': 10, 'customer': 10, 'supplier': 10, 'warehouse': 1}
PRO_LIMITS = {'item': 2000, 'warehouse': 10}
FREE_USER_LIMIT = 1
PRO_USER_LIMIT = 3
MASTER_LABELS = {'item': 'Barang & Jasa', 'customer': 'Pelanggan', 'supplier': 'Pemasok', 'warehouse': 'Gudang'}
INVOICE_KINDS = ('sale', 'purchase')
CASH_KINDS = ('cash_in', 'cash_out', 'bank_in', 'bank_out')
FREE_INVOICE_LIMIT = 10
FREE_CASH_LIMIT = 60
FREE_JOURNAL_LIMIT = 30
FREE_TOTAL_LIMIT = 100
PRO_INVOICE_LIMIT = 2000

def master_limit(plan, kind):
    return (PRO_LIMITS if plan == 'PRO' else FREE_LIMITS).get(kind)

def document_quota_error(plan, kind, counts):
    """Return a friendly rejection message for adding one document.

    counts: mapping of kind -> count in target company/month, excluding the
    document being moved to this month if applicable. Same-month edits need
    not call this checker because they do not use another slot.
    """
    invoices = sum(counts.get(k, 0) for k in INVOICE_KINDS)
    if plan == 'PRO':
        if kind in INVOICE_KINDS and invoices >= PRO_INVOICE_LIMIT:
            return 'Batas PRO 2000 faktur/bulan gabungan'
        return None
    if kind == 'opening':
        return None
    if kind in INVOICE_KINDS and counts.get(kind, 0) >= FREE_INVOICE_LIMIT:
        label = 'Faktur Penjualan' if kind == 'sale' else 'Faktur Pembelian'
        return f'Kuota FREE {label}: {FREE_INVOICE_LIMIT} faktur/bulan sudah habis. Upgrade PRO.'
    if kind in CASH_KINDS and sum(counts.get(k, 0) for k in CASH_KINDS) >= FREE_CASH_LIMIT:
        return f'Kuota FREE Kas & Bank: {FREE_CASH_LIMIT} transaksi/bulan sudah habis. Upgrade PRO.'
    if kind == 'journal' and counts.get('journal', 0) >= FREE_JOURNAL_LIMIT:
        return f'Kuota FREE Jurnal Umum: {FREE_JOURNAL_LIMIT} transaksi/bulan sudah habis. Upgrade PRO.'
    total = sum(n for k, n in counts.items() if k != 'opening')
    if total >= FREE_TOTAL_LIMIT:
        return f'Kuota total FREE {FREE_TOTAL_LIMIT} transaksi/bulan sudah habis. Upgrade PRO.'
    return None

def quota_rows():
    """Shared comparison values for plan and upgrade screens."""
    return [
        ('Barang & Jasa', str(FREE_LIMITS['item']), f"{PRO_LIMITS['item']:,}".replace(',', '.')),
        ('Pelanggan', str(FREE_LIMITS['customer']), 'Tanpa batas kuota'),
        ('Pemasok', str(FREE_LIMITS['supplier']), 'Tanpa batas kuota'),
        ('Pengguna (termasuk Owner)', str(FREE_USER_LIMIT), str(PRO_USER_LIMIT)),
        ('Gudang', str(FREE_LIMITS['warehouse']), str(PRO_LIMITS['warehouse'])),
        ('Faktur penjualan & pembelian (per bulan)', f'{FREE_INVOICE_LIMIT} penjualan + {FREE_INVOICE_LIMIT} pembelian', f'{PRO_INVOICE_LIMIT:,}'.replace(',', '.') + ' gabungan'),
        ('Kas & Bank (gabungan/bulan)', str(FREE_CASH_LIMIT), 'Tanpa batas kuota bulanan'),
        ('Jurnal Umum (per bulan)', str(FREE_JOURNAL_LIMIT), 'Tanpa batas kuota bulanan'),
        ('Total transaksi operasional (per bulan)', str(FREE_TOTAL_LIMIT), 'Tidak ada batas total bulanan'),
    ]
