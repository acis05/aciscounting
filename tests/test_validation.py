import unittest
from datetime import date, datetime
from decimal import Decimal
from app.validation import iso_date, numeric, line_warehouse, COA_LABELS, format_quantity

class ValidationTests(unittest.TestCase):
    def test_dates(self):
        for value in ['19/12/2026', '19-12-2026', '19.12.2026', '2026-12-19', date(2026,12,19), datetime(2026,12,19,10)]:
            self.assertEqual(iso_date(value), '2026-12-19')
        self.assertEqual(iso_date('1/2/2026'), '2026-02-01')
        self.assertEqual(iso_date('29/2/2024'), '2024-02-29')
        for value in ['31/2/2026','29/2/2026','20261219','',None,'32/12/2026']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                iso_date(value)

    def test_decimals(self):
        self.assertEqual(numeric('12.345'), Decimal('12.35'))
        self.assertEqual(numeric('0.12345',4), Decimal('0.1235'))
        self.assertEqual(numeric(''), Decimal('0.00'))
        for value in ['NaN','Infinity','-Infinity','abc','10000000000000000']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                numeric(value)

    def test_quantity_display(self):
        for value,expected in [('9.0000','9'),('9.2500','9,25'),('1000.0000','1000'),('1E+3','1000'),('0.0001','0,0001'),('-0.0000','0'),('-12.1250','-12,125'),(Decimal('12.0000'),'12'),(None,'0')]:
            with self.subTest(value=value):
                self.assertEqual(format_quantity(value),expected)

    def test_old_and_new_warehouses(self):
        self.assertEqual(line_warehouse({}, 3), 3)
        self.assertEqual(line_warehouse({'warehouse_id':'0'}, 3), 3)
        self.assertEqual(line_warehouse({'warehouse_id':5}, 3), 5)
        self.assertEqual(line_warehouse({'warehouse_id':5}, None), 5)
        self.assertEqual(line_warehouse({}, None), 0)

    def test_coa_types(self):
        self.assertEqual(len(COA_LABELS), 12)
        self.assertIn('receivable', COA_LABELS)
        self.assertIn('payable', COA_LABELS)

if __name__ == '__main__':
    unittest.main()
