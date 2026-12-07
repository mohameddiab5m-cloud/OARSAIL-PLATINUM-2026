import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
class Stage45RemainingFormsEditing(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'s45.sqlite'; db.initialize(self.path)
 def tearDown(self): self.tmp.cleanup()
 def test_equipment_edit_is_audited_without_direct_stock_quantity_change(self):
  with db.get_connection(self.path) as c:
   eid=c.execute("INSERT INTO equipment_inventory(equipment_name,quantity,unit,notes) VALUES('مجداف',2,'قطعة','قديم')").lastrowid
  db.edit_record('equipment_inventory',eid,{'notes':'تصحيح'},1,'تعديل ملاحظات الصنف',self.path)
  with db.get_connection(self.path) as c: row=c.execute('SELECT quantity,notes FROM equipment_inventory WHERE equipment_id=?',(eid,)).fetchone()
  self.assertEqual(tuple(row),(2.0,'تصحيح')); self.assertEqual(len(db.audit_history('equipment_inventory',eid,self.path)),1)
  with self.assertRaises(ValueError): db.edit_record('equipment_inventory',eid,{'quantity':3},1,'تعديل كمية مباشرة',self.path)
 def test_attendance_date_edit_is_audited(self):
  with db.get_connection(self.path) as c:
   plan=c.execute("SELECT plan_id FROM subscription_plans LIMIT 1").fetchone()
   if not plan: self.skipTest('No seed plan')
   sale=c.execute("INSERT INTO subscription_sales(sale_date,plan_id,amount,payment_method,payment_account_code) VALUES('2026-06-01',?,100,'Cash','101')",(plan[0],)).lastrowid
   aid=c.execute("INSERT INTO subscription_attendance(sale_id,attendance_date,activity_name) VALUES(?,'2026-06-02','Rowing')",(sale,)).lastrowid
  db.edit_record('subscription_attendance',aid,{'attendance_date':'12/06/2026','notes':'تصحيح'},1,'تصحيح الحضور',self.path)
  with db.get_connection(self.path) as c: row=c.execute('SELECT attendance_date,notes FROM subscription_attendance WHERE attendance_id=?',(aid,)).fetchone()
  self.assertEqual(tuple(row),('2026-06-12','تصحيح'))
 def test_financial_amounts_remain_protected(self):
  with self.assertRaises(ValueError): db.edit_record('equipment_inventory',1,{'quantity':5,'amount':20},1,'سبب',self.path)
 def test_ui_actions_exist(self):
  source=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
  self.assertIn('edit_selected_record_fields("equipment_inventory")',source)
  self.assertIn('edit_selected_record_fields("subscription_attendance")',source)
if __name__=='__main__': unittest.main()
