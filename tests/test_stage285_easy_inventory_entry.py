import sys, tempfile, shutil, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class EasyInventoryEntryTests(unittest.TestCase):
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

    def add_item(self,name='مجداف اختبار'):
        return db.add_inventory_item({'equipment_name':name,'unit':'قطعة','minimum_quantity':2,'condition_status':'GOOD'},None,self.path)

    def journal_totals(self,jid):
        with db.get_connection(self.path) as c:
            r=c.execute('SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE journal_id=?',(jid,)).fetchone()
            return tuple(round(float(x or 0),2) for x in r)

    def test_create_item_without_fake_stock_balance(self):
        eid=self.add_item()
        with db.get_connection(self.path) as c:
            r=c.execute('SELECT quantity,opening_quantity,minimum_quantity FROM equipment_inventory WHERE equipment_id=?',(eid,)).fetchone()
        self.assertEqual(tuple(r),(0.0,0.0,2.0))

    def test_opening_balance_posts_once_and_balances(self):
        eid=self.add_item()
        r=db.post_inventory_opening_balance(eid,'2026-11-01',10,5,None,self.path)
        self.assertEqual(r['total_cost'],50)
        self.assertEqual(self.journal_totals(r['journal_id']),(50,50))
        with self.assertRaises(ValueError):
            db.post_inventory_opening_balance(eid,'2026-11-01',10,5,None,self.path)
        report=db.inventory_valuation_report('2026-11-01','2026-11-30',self.path)
        row=next(x for x in report['rows'] if x['equipment_id']==eid)
        self.assertEqual(row['quantity'],10)
        self.assertEqual(row['stock_value'],50)

    def test_receipt_and_issue_post_balanced_journals_and_weighted_average(self):
        eid=self.add_item()
        opening=db.post_inventory_opening_balance(eid,'2026-11-01',10,5,None,self.path)
        receipt=db.add_inventory_movement({'equipment_id':eid,'movement_type':'IN','movement_date':'2026-11-02',
            'quantity':5,'unit_cost':7,'source_account_code':'101'},None,self.path)
        issue=db.add_inventory_movement({'equipment_id':eid,'movement_type':'OUT','movement_date':'2026-11-03',
            'quantity':3,'expense_account_code':'5200'},None,self.path)
        self.assertEqual(self.journal_totals(receipt['journal_id']),(35,35))
        self.assertEqual(self.journal_totals(issue['journal_id']),(17,17))
        report=db.inventory_valuation_report('2026-11-01','2026-11-30',self.path)
        row=next(x for x in report['rows'] if x['equipment_id']==eid)
        self.assertEqual(row['quantity'],12)
        self.assertAlmostEqual(row['stock_value'],68,places=2)
        self.assertEqual(row['movement_count'],2)

    def test_prevent_overspend_and_backdated_movement(self):
        eid=self.add_item()
        db.post_inventory_opening_balance(eid,'2026-11-01',4,10,None,self.path)
        with self.assertRaises(ValueError):
            db.add_inventory_movement({'equipment_id':eid,'movement_type':'OUT','movement_date':'2026-11-02',
                'quantity':5,'expense_account_code':'5200'},None,self.path)
        db.add_inventory_movement({'equipment_id':eid,'movement_type':'IN','movement_date':'2026-11-05',
            'quantity':2,'unit_cost':12,'source_account_code':'101'},None,self.path)
        backdated=db.add_inventory_movement({'equipment_id':eid,'movement_type':'IN','movement_date':'2026-11-04',
            'quantity':2,'unit_cost':12,'source_account_code':'101'},None,self.path)
        self.assertEqual(backdated['total_cost'],24)
        report=db.inventory_valuation_report('2026-11-01','2026-11-30',self.path)
        row=next(x for x in report['rows'] if x['equipment_id']==eid)
        self.assertEqual(row['quantity'],8)

    def test_backdated_receipt_revalues_later_issue_and_its_journal(self):
        eid=self.add_item()
        db.post_inventory_opening_balance(eid,'2026-11-01',10,10,None,self.path)
        issue=db.add_inventory_movement({'equipment_id':eid,'movement_type':'OUT','movement_date':'2026-11-10',
            'quantity':5,'expense_account_code':'5200'},None,self.path)
        with db.get_connection(self.path) as c:
            before=c.execute("SELECT debit FROM journal_lines WHERE journal_id=? AND account_code='5200'",(issue['journal_id'],)).fetchone()[0]
        self.assertEqual(before,50.0)
        receipt=db.add_inventory_movement({'equipment_id':eid,'movement_type':'IN','movement_date':'2026-11-05',
            'quantity':10,'unit_cost':20,'source_account_code':'101'},None,self.path)
        with db.get_connection(self.path) as c:
            after=c.execute("SELECT debit FROM journal_lines WHERE journal_id=? AND account_code='5200'",(issue['journal_id'],)).fetchone()[0]
            movement=c.execute('SELECT unit_cost,total_cost FROM inventory_movements WHERE movement_id=?',(1,)).fetchone()
        self.assertEqual(after,75.0)
        self.assertAlmostEqual(movement['unit_cost'],15.0,places=4)
        self.assertEqual(movement['total_cost'],75.0)
        self.assertEqual(len(receipt['revalued_later_issues']),1)

    def test_backdated_revaluation_refuses_closed_affected_period(self):
        eid=self.add_item()
        db.post_inventory_opening_balance(eid,'2026-11-01',10,10,None,self.path)
        db.add_inventory_movement({'equipment_id':eid,'movement_type':'OUT','movement_date':'2026-11-10',
            'quantity':5,'expense_account_code':'5200'},None,self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO accounting_periods(date_from,date_to,status) VALUES('2026-11-01','2026-11-30','CLOSED')")
        with self.assertRaisesRegex(ValueError,'فترة مغلقة'):
            db.add_inventory_movement({'equipment_id':eid,'movement_type':'IN','movement_date':'2026-11-05',
                'quantity':10,'unit_cost':20,'source_account_code':'101'},None,self.path)
        report=db.inventory_valuation_report('2026-11-01','2026-11-30',self.path)
        row=next(x for x in report['rows'] if x['equipment_id']==eid)
        self.assertEqual(row['quantity'],5)
        self.assertEqual(row['stock_value'],50)

    def test_issue_blocked_when_opening_cost_unknown(self):
        eid=self.add_item()
        with db.get_connection(self.path) as c:
            c.execute('UPDATE equipment_inventory SET opening_quantity=3,quantity=3,opening_date=? WHERE equipment_id=?',('2026-11-01',eid))
        with self.assertRaises(ValueError):
            db.add_inventory_movement({'equipment_id':eid,'movement_type':'OUT','movement_date':'2026-11-02',
                'quantity':1,'expense_account_code':'5200'},None,self.path)

    def test_item_with_unposted_legacy_opening_must_be_valued_before_movement(self):
        eid=self.add_item()
        with db.get_connection(self.path) as c:
            c.execute('UPDATE equipment_inventory SET opening_quantity=3,quantity=3,opening_date=? WHERE equipment_id=?',('2026-11-01',eid))
        with self.assertRaisesRegex(ValueError,'رصيد افتتاحي غير مرحّل'):
            db.add_inventory_movement({'equipment_id':eid,'movement_type':'IN','movement_date':'2026-11-02',
                'quantity':2,'unit_cost':10,'source_account_code':'101'},None,self.path)

    def test_item_duplicate_is_rejected(self):
        self.add_item()
        with self.assertRaises(ValueError):
            self.add_item()

if __name__=='__main__':
    unittest.main()
