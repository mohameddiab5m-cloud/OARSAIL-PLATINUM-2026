import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class Stage260FourRequiredReports(unittest.TestCase):
    def test_four_separate_reports_are_selectable_and_dispatched(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        names = (
            'تقرير إيرادات الكاياك كاملًا',
            'تقرير إيرادات التجديف كاملًا',
            'تقرير صافي إيرادات الكاياك النقدية',
            'تقرير صافي إيرادات التجديف النقدية',
        )
        catalog = source[source.index('report_catalog = {'):source.index('report_center=')]
        self.assertIn('"الصندوق والتحصيل":', catalog)
        for name in names:
            self.assertIn(name, catalog)
        self.assertIn('def select_report_choice(_event=None):', source)
        self.assertIn('report_scope.set(report_choice.get())', source)
        self.assertIn('def on_report_scope_selected(_event=None):', source)

    def test_cash_net_reports_deduct_paid_captain_payments_only(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('db.captain_wage_period_summary(date_from,date_to,path=db.DB_PATH)', source)
        self.assertIn('wage_summary["kayak"] if kayak else wage_summary["rowing"]', source)
        self.assertIn('item.get("paid_amount")', source)
        self.assertIn('result_net = round(cash_total-wages_total,2)', source)

    def test_full_revenue_reports_include_all_collection_methods_via_total_amount(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('total_amount, cash_amount FROM revenues', source)
        # Current implementation reports revenue and collection channels from the
        # authoritative revenue table, and rowing subscription sales separately
        # by one-session versus multi-session plan classification.
        self.assertIn('SUM(ss.amount)', source)
        self.assertIn('sp.sessions_count=1', source)
        self.assertIn('sp.sessions_count>1', source)
        self.assertIn('SUM(total_amount)', source)

if __name__ == '__main__':
    unittest.main()
