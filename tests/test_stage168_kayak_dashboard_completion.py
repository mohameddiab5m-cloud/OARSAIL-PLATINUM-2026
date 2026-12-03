from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
class Stage168KayakDashboardCompletionTests(unittest.TestCase):
    def test_recent_revenue_table_has_full_collection_split_and_commission(self):
        for field in ('cash_amount','bank_amount','vodafone_amount','waffarha_amount','commission_amount','net_amount'):
            self.assertIn(f'"{field}"',APP)
        self.assertIn('"فودافون"',APP)
        self.assertIn('عمولة وفرها:',APP)
    def test_daily_summary_subtracts_platform_commission_and_captain_wages(self):
        self.assertIn('SUM(waffarha_commission_amount),0) commission',APP)
        self.assertIn('gross-commission-wages',APP)
    def test_daily_collection_breakdown_has_four_methods(self):
        for label in ('نقدي','بنك','فودافون كاش','وفرها'):
            self.assertIn(f'("{label}"',APP)
        self.assertIn('ملخص التحصيل اليومي',APP)
    def test_captain_summary_keeps_accrued_paid_and_remaining(self):
        for field in ('earned','paid','remaining'):
            self.assertIn(f'"{field}"',APP)
        self.assertIn('الكباتن وتشغيلاتهم وقيمة الريت المسجل',APP)
    def test_release_version_matches_installer(self):
        version=(ROOT/'VERSION.txt').read_text().strip()
        installer=(ROOT/'installer'/'OarSailPro.iss').read_text(encoding='utf-8-sig')
        self.assertTrue(version)
        self.assertIn(f'#define MyAppVersion "{version}"',installer)
if __name__=='__main__': unittest.main()
