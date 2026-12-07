import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage43UniversalDateCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage43.sqlite'
        db.initialize(self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_generic_captain_payment_date_edit_is_blocked(self):
        with db.get_connection(self.path) as c:
            captain=c.execute("INSERT INTO captains(captain_name,is_active) VALUES('كابتن اختبار',1)").lastrowid
            payment=c.execute("INSERT INTO captain_payments(payment_date,captain_id,wage_type,amount) VALUES('2026-11-14',?,'KAYAK_DAILY',320)",(captain,)).lastrowid
        with self.assertRaisesRegex(ValueError,'لا يسمح بتعديل'):
            db.edit_record('captain_payments',payment,{'payment_date':'12/06/2026'},7,'تصحيح تاريخ التسجيل',self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute('SELECT payment_date FROM captain_payments WHERE payment_id=?',(payment,)).fetchone()[0],'2026-11-14')

    def test_ui_limits_date_editing_to_operational_workspaces(self):
        source=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
        for table in ('reservations','operation_permits','subscription_attendance','rowing_sessions'):
            self.assertIn(f'edit_selected_record_date("{table}")',source)
        self.assertIn('edit_selected_record_date("revenues")',source)
        for table in ('expenses','captain_payments','subscription_sales'):
            self.assertNotIn(f'edit_selected_record_date("{table}")',source)
        self.assertIn('def edit_selected_record_date(self, table):',source)
    def test_amount_changes_remain_blocked(self):
        with self.assertRaisesRegex(ValueError,'لا يسمح بتعديل'):
            db.edit_record('captain_payments',1,{'amount':999},7,'سبب',self.path)

if __name__=='__main__': unittest.main()
