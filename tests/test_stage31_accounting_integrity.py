import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class AccountingIntegrityReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'integrity.sqlite'
        db.initialize(self.path)
        import security_adapter
        with db.get_connection(self.path) as c:
            security_adapter.create_first_admin(c, 'admin_test', 'مدير', 'TestPass#2026Strong')
    def tearDown(self): self.tmp.cleanup()

    def test_clean_database_is_reported_as_ok_and_read_only(self):
        with db.get_connection(self.path) as c:
            before = c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0]
        report = db.accounting_integrity_review('2026-06-11', '2026-11-30', self.path)
        with db.get_connection(self.path) as c:
            after = c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0]
        self.assertEqual(report['sqlite_integrity'], 'ok')
        self.assertTrue(report['ok'])
        self.assertEqual(before, after)

    def test_flags_unbalanced_posted_entry_and_unknown_account_type(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO accounts(account_code,account_name,account_type) VALUES('X999','حساب غير مصنف','MYSTERY')")
            c.execute("INSERT INTO journal_entries(journal_date,transaction_type,description,is_posted) VALUES('2026-11-12','TEST','قيد غير متوازن',1)")
            jid = c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)", (jid,'101',100,0))
        report = db.accounting_integrity_review('2026-11-01', '2026-11-30', self.path)
        self.assertFalse(report['ok'])
        self.assertEqual(len(report['invalid_accounts']), 1)
        self.assertEqual(len(report['unbalanced_posted_entries']), 1)

    def test_accepts_historical_dates_before_1900(self):
        report = db.accounting_integrity_review('1899-12-31', '1899-12-31', self.path)
        self.assertEqual(report['date_from'], '1899-12-31')

if __name__ == '__main__': unittest.main()
