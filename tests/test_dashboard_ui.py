from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as NS
import unittest
from app.dashboard_ui import dashboard_metrics, document_url, selected_month

class DashboardTests(unittest.TestCase):
    def test_selected_period_and_balances(self):
        today=date(2026,12,20)
        def j(day,kind,debit=0,credit=0):
            return NS(date=day,kind=kind,debit=D(debit),credit=D(credit))
        rows=[j('2025-12-31','cash',100),j('2026-10-01','income',credit=50),
              j('2026-11-02','income',credit=100),j('2026-11-02','cash',100),
              j('2026-12-02','income',credit=200),j('2026-12-03','contra_income',20),
              j('2026-12-03','cogs',60),j('2026-12-03','expense',10),
              j('2026-12-04','cash',50),j('2026-12-04','bank',credit=10),
              j('2026-12-04','receivable',70),j('2026-12-21','cash',999),
              j('2026-12-21','income',credit=999)]
        ui=dashboard_metrics(rows,lambda r:r.kind,'2026-12',today)
        self.assertEqual([k['value'] for k in ui['cards']],[D(180),D(110),D(240),D(70)])
        self.assertEqual(ui['cards'][0]['change'],D(80))
        self.assertEqual(ui['chart'][-1]['value'],D(180))
        november=dashboard_metrics(rows,lambda r:r.kind,'2026-11',today)
        self.assertEqual([k['value'] for k in november['cards']],[D(100),D(100),D(200),D(0)])
        self.assertEqual(november['end'],'2026-11-30')
    def test_empty_negative_invalid_and_year_boundary(self):
        today=date(2026,1,5)
        for period in ['', 'invalid','2026-13','2027-01','0001-01']:
            self.assertEqual(selected_month(period,today),date(2026,1,1))
        ui=dashboard_metrics([],lambda r:r.kind,'',today)
        self.assertEqual(ui['chart'][0]['year'],2025)
        self.assertEqual(ui['chart'][-1]['percent'],0)
        self.assertIsNone(ui['cards'][0]['change'])
        ui=dashboard_metrics([NS(date='2026-01-01',kind='contra_income',debit=D(25),credit=D(0))],lambda r:r.kind,'',today)
        self.assertEqual(ui['chart'][-1]['value'],-25)
        self.assertEqual(ui['chart'][-1]['percent'],100)
    def test_search_link_legacy_bank(self):
        self.assertEqual(document_url(NS(kind='bank_in',id=7)),'/documents/cash_in?view=list#doc-7')

if __name__=='__main__':unittest.main()
