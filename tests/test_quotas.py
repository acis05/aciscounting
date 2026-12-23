import unittest
from app.quotas import master_limit, document_quota_error, quota_rows

class QuotaPolicyTests(unittest.TestCase):
    def test_master_limits_independent(self):
        self.assertEqual([master_limit('FREE', k) for k in ('item','customer','supplier','warehouse')],[10,10,10,1])
        self.assertIsNone(master_limit('FREE','coa'))
        self.assertEqual(master_limit('PRO','item'),2000)
        self.assertEqual(master_limit('PRO','warehouse'),10)
        for k in ('customer','supplier','coa'):
            self.assertIsNone(master_limit('PRO',k))

    def test_invoice_quotas_independent(self):
        counts={'sale':9,'purchase':9}
        for k in ('sale','purchase'):
            self.assertIsNone(document_quota_error('FREE',k,counts))
        counts['sale']+=1
        self.assertIn('Faktur Penjualan: 10 faktur/bulan',document_quota_error('FREE','sale',counts))
        self.assertIsNone(document_quota_error('FREE','purchase',counts))
        counts['purchase']+=1
        self.assertIn('Faktur Pembelian: 10 faktur/bulan',document_quota_error('FREE','purchase',counts))
        self.assertIsNone(document_quota_error('FREE','sale_receipt',counts))
        self.assertIsNone(document_quota_error('FREE','sale',{'purchase':10}))

    def test_old_transaction_sublimits_unchanged(self):
        counts={'cash_in':20,'cash_out':20,'bank_in':10,'bank_out':9}
        for k in counts:
            self.assertIsNone(document_quota_error('FREE',k,counts))
        counts['bank_out']+=1
        for k in counts:
            self.assertIn('60 transaksi/bulan',document_quota_error('FREE',k,counts))
        self.assertIsNone(document_quota_error('FREE','journal',{'journal':29}))
        self.assertIn('30 transaksi/bulan',document_quota_error('FREE','journal',{'journal':30}))

    def test_total_boundary_and_every_kind(self):
        # 99 operational docs, not 99+opening.
        counts={'sale':4,'purchase':5,'cash_in':28,'cash_out':30,'journal':29,'sale_receipt':2,'purchase_payment':1,'opening':40}
        for k in ('sale','purchase','cash_in','cash_out','bank_in','bank_out','journal','sale_receipt','purchase_payment'):
            self.assertIsNone(document_quota_error('FREE',k,counts),k)
        counts['purchase_payment']+=1
        for k in ('sale','purchase','cash_in','cash_out','bank_in','bank_out','journal','sale_receipt','purchase_payment','transfer','adjust','sale_return','purchase_return'):
            self.assertIn('total FREE 100',document_quota_error('FREE',k,counts),k)
        self.assertIsNone(document_quota_error('FREE','opening',counts))

    def test_existing_pro_capacity_and_expiry_rules(self):
        counts={'sale':1000,'purchase':999,'cash_in':9999,'journal':9999}
        for k in ('sale','purchase','cash_in','journal','sale_receipt','purchase_payment'):
            self.assertIsNone(document_quota_error('PRO',k,counts))
        counts['sale']+=1
        self.assertIn('2000 faktur/bulan',document_quota_error('PRO','purchase',counts))
        self.assertIsNone(document_quota_error('PRO','journal',counts))
        self.assertIn('10 faktur/bulan',document_quota_error('FREE','sale',counts))

    def test_comparison_is_policy_derived(self):
        rows={label:(free,pro) for label,free,pro in quota_rows()}
        self.assertEqual(rows['Barang & Jasa'],('10','2.000'))
        self.assertEqual(rows['Gudang'],('1','10'))
        self.assertEqual(rows['Pengguna (termasuk Owner)'],('1','3'))
        self.assertEqual(rows['Faktur penjualan & pembelian (per bulan)'],('10 penjualan + 10 pembelian','2.000 gabungan'))
        self.assertEqual(rows['Total transaksi operasional (per bulan)'][0],'100')

if __name__=='__main__':unittest.main()
