import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage44SafeFieldEditingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'s44.sqlite'; db.initialize(self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_boat_notes_and_capacity_edit_audited(self):
        with db.get_connection(self.path) as c:
            bid=c.execute("INSERT INTO boats(boat_name,boat_type,participant_capacity,status,notes) VALUES('قارب','KAYAK',2,'AVAILABLE','قديم')").lastrowid
        db.edit_record('boats',bid,{'participant_capacity':3,'notes':'تم التصحيح'},1,'تصحيح بيانات المركب',self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT participant_capacity,notes FROM boats WHERE boat_id=?',(bid,)).fetchone()
        self.assertEqual(tuple(row),(3,'تم التصحيح'))
        self.assertEqual(len(db.audit_history('boats',bid,self.path)),2)
    def test_reservation_operational_fields_editable_without_amount(self):
        with db.get_connection(self.path) as c:
            cid=c.execute("INSERT INTO customers(customer_name) VALUES('عميل')").lastrowid
            rid=c.execute("INSERT INTO reservations(reservation_date,customer_id,participants,total_amount,status) VALUES('2026-06-12',?,2,300,'NEW')",(cid,)).lastrowid
        db.edit_record('reservations',rid,{'participants':3,'status':'CONFIRMED'},1,'تصحيح عدد المشاركين',self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT participants,total_amount FROM reservations WHERE reservation_id=?',(rid,)).fetchone()
        self.assertEqual(tuple(row),(3,300))
    def test_amounts_and_account_codes_still_protected(self):
        with self.assertRaises(ValueError):
            db.edit_record('expenses',1,{'amount':999},1,'سبب',self.path)
    def test_ui_has_safe_edit_actions(self):
        source=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
        # Boats use the dedicated master-data editor (allow-list + reason + audit),
        # while reservations use the operational safe-field editor.
        self.assertIn('edit_selected_master_record("boats")',source)
        self.assertIn('edit_selected_record_fields("reservations")',source)
        for table in ('revenues','expenses'):
            self.assertIn(f'edit_selected_record_fields("{table}")',source)
        self.assertIn('show_kayak_captain_rates',source)
        # Revenue dates are now exposed through the dedicated reversal/repost workflow.
        self.assertIn('edit_selected_record_date("revenues")',source)
        self.assertIn('هل تريد تصحيح القيد المحاسبي؟',source)
        # Expense dates remain protected by the existing policy.
        self.assertNotIn('edit_selected_record_date("expenses")',source)
        self.assertNotIn('edit_selected_record_fields("subscription_sales")',source)

if __name__=='__main__': unittest.main()
