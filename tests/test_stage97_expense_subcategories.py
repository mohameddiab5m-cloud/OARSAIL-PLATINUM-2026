import os, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class ExpenseSubcategoryStage97Tests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.sqlite'); os.close(fd)
        db.initialize(self.path)
    def tearDown(self):
        if os.path.exists(self.path): os.remove(self.path)
    def test_all_requested_main_categories_and_subcategories_are_seeded(self):
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM expense_main_categories').fetchone()[0], 13)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM expense_subcategories').fetchone()[0], 85)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expense_subcategories WHERE classification='EXPENSE'").fetchone()[0], 68)
    def test_all_expense_subcategories_have_active_expense_accounts_and_legacy_bridge(self):
        with db.get_connection(self.path) as c:
            rows=c.execute("""SELECT s.sub_category_name,s.account_code,a.account_type,ec.category_id
                FROM expense_subcategories s LEFT JOIN accounts a ON a.account_code=s.account_code
                LEFT JOIN expense_categories ec ON ec.category_name=s.sub_category_name
                WHERE s.classification='EXPENSE'""").fetchall()
        self.assertEqual(len(rows),68)
        for row in rows:
            self.assertEqual(row['account_type'],'EXPENSE',row['sub_category_name'])
            self.assertIsNotNone(row['category_id'],row['sub_category_name'])
    def test_capex_advances_and_transfers_are_not_misclassified_as_expenses(self):
        with db.get_connection(self.path) as c:
            counts=dict(c.execute("SELECT classification,COUNT(*) FROM expense_subcategories WHERE classification!='EXPENSE' GROUP BY classification").fetchall())
            self.assertEqual(counts,{'ASSET':6,'ADVANCE':4,'CAPTAIN_WAGE':2,'TRANSFER':5})
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expense_categories ec JOIN expense_subcategories s ON s.sub_category_name=ec.category_name WHERE s.classification!='EXPENSE'").fetchone()[0],0)
    def test_migration_is_idempotent_and_does_not_duplicate_subcategories(self):
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM expense_subcategories').fetchone()[0],85)

if __name__ == '__main__': unittest.main()
