import os, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class LegalAccountantExpenseTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.sqlite'); os.close(fd)
        db.initialize(self.path)
    def tearDown(self):
        if os.path.exists(self.path): os.remove(self.path)
    def test_separate_expense_account_and_category_seeded(self):
        # Use the application's connection factory: sqlite3's native context
        # manager commits/rolls back but does not close the connection. Leaving
        # it open prevents Windows from deleting the temporary database in tearDown.
        with db.get_connection(self.path) as c:
            account = c.execute("SELECT account_name,account_type FROM accounts WHERE account_code='6202'").fetchone()
            category = c.execute("SELECT expense_account_code FROM expense_categories WHERE category_name='أتعاب المحاسب القانوني'").fetchone()
        self.assertEqual(tuple(account) if account else None, ('أتعاب المحاسب القانوني','EXPENSE'))
        self.assertEqual(tuple(category) if category else None, ('6202',))

if __name__ == '__main__': unittest.main()
