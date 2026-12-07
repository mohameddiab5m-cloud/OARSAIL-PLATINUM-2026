import sys, tempfile, shutil, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class HistoricalInventoryDateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=str(Path(self.tmp.name)/'inventory.sqlite')
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.executemany("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type,is_active) VALUES(?,?,?,1)",[
                ('101','الصندوق','ASSET'),('1300','المخزون','ASSET'),
                ('3090','تسوية الأرصدة الافتتاحية','EQUITY'),('5200','مصروفات تشغيل','EXPENSE')])

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_zero_stock_item_has_no_fake_opening_date(self):
        eid=db.add_inventory_item({'equipment_name':'صنف تاريخي','created_date':'2026-12-02'},None,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute('SELECT opening_quantity,opening_date FROM equipment_inventory WHERE equipment_id=?',(eid,)).fetchone()
        self.assertEqual(float(row['opening_quantity']),0.0)
        self.assertIsNone(row['opening_date'])

    def test_new_item_accepts_movement_before_1900_and_report_includes_it(self):
        eid=db.add_inventory_item({'equipment_name':'صنف قديم'},None,self.path)
        result=db.add_inventory_movement({'equipment_id':eid,'movement_type':'IN',
            'movement_date':'1899-12-31','quantity':4,'unit_cost':2.5,'source_account_code':'101'},None,self.path)
        self.assertEqual(result['total_cost'],10.0)
        report=db.inventory_valuation_report('1899-01-01','1899-12-31',self.path)
        row=next(x for x in report['rows'] if x['equipment_id']==eid)
        self.assertEqual(row['quantity'],4.0)
        self.assertEqual(row['stock_value'],10.0)
        self.assertEqual(row['movement_count'],1)

    def test_existing_opening_balance_still_blocks_pre_opening_movement(self):
        eid=db.add_inventory_item({'equipment_name':'صنف برصيد افتتاحي'},None,self.path)
        db.post_inventory_opening_balance(eid,'1899-12-31',3,4,None,self.path)
        with self.assertRaisesRegex(ValueError,'يسبق تاريخ رصيد المخزون'):
            db.add_inventory_movement({'equipment_id':eid,'movement_type':'IN',
                'movement_date':'1899-12-30','quantity':1,'unit_cost':2,'source_account_code':'101'},None,self.path)

if __name__=='__main__':
    unittest.main()
