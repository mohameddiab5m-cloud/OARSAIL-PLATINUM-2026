import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage343LegacyWageReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'stage343.sqlite'
        db.initialize(self.path)
        from security_adapter import create_first_admin
        with db.get_connection(self.path) as c:
            create_first_admin(c, 'stage343_admin', 'مدير اختبار', 'Stage343#SecurePass')
            self.user = c.execute("SELECT user_id FROM users WHERE username='stage343_admin'").fetchone()[0]
            self.captain = c.execute("INSERT INTO captains(captain_name) VALUES('كابتن تاريخي')").lastrowid
            self.jid = db.post_journal(c, '2026-10-31', 'LEGACY_TEST', 9001,
                'قيد أجور تاريخي للتجربة', [('5102', 300, 0), ('205', 300, 0), ('101', 0, 300), ('5102', 0, 300)], self.user)

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_only_report_lists_legacy_lines_and_totals(self):
        before = db.journal_correction_history(path=self.path)
        report = db.captain_wage_legacy_account_reconciliation('2026-10-01', '2026-10-31', self.path)
        after = db.journal_correction_history(path=self.path)
        self.assertEqual(report['line_count'], 1)
        self.assertEqual(report['unmatched_line_count'], 1)
        self.assertEqual(report['lines'][0]['account_code'], '205')
        self.assertEqual(report['lines'][0]['debit'], 300)
        self.assertEqual(report['totals'][0]['net_debit'], 300)
        self.assertEqual(before, after)

    def test_date_filter_excludes_other_periods(self):
        report = db.captain_wage_legacy_account_reconciliation('2026-11-01', '2026-11-30', self.path)
        self.assertEqual(report['line_count'], 0)
        self.assertEqual(report['totals'], [])

    def test_invalid_date_range_is_rejected(self):
        with self.assertRaises(ValueError):
            db.captain_wage_legacy_account_reconciliation('2026-11-30', '2026-11-01', self.path)


if __name__ == '__main__':
    unittest.main()
