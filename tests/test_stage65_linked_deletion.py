import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import database as db

class Stage65LinkedDeletionTests(unittest.TestCase):
    def setUp(self):
        self.td=tempfile.TemporaryDirectory(); self.root=Path(self.td.name); self.path=self.root/'live.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT OR IGNORE INTO activities(activity_name,revenue_account_code) VALUES('KAYAKING','402')")
            c.execute("INSERT OR IGNORE INTO expense_categories(category_name,expense_account_code) VALUES('اختبار','6200')")
            c.commit()
        self.backups=self.root/'backups'
        self.patcher=patch.object(db,'BACKUP_DIR',self.backups); self.patcher.start()
    def tearDown(self): self.patcher.stop(); self.td.cleanup()
    def test_delete_revenue_removes_journals_and_keeps_audit_and_backup(self):
        with db.get_connection(self.path) as c: aid=c.execute("SELECT activity_id FROM activities").fetchone()[0]
        rid=db.add_revenue({'revenue_date':'2026-06-11','activity_id':aid,'total_amount':100,'cash_amount':50,'bank_amount':0,'vodafone_amount':0,'waffarha_amount':50,'revenue_account_code':'402'},None,self.path)
        db.add_waffarha_collection({'collection_date':'2026-06-12','revenue_id':rid,'amount':20,'bank_account_code':'102'},None,self.path)
        result=db.delete_financial_source('REVENUE',rid,None,self.path)
        self.assertGreaterEqual(result['journal_count'],4)
        with db.get_connection(self.path) as c:
            self.assertIsNone(c.execute('SELECT 1 FROM revenues WHERE revenue_id=?',(rid,)).fetchone())
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE reference_id=?",(rid,)).fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM waffarha_collections WHERE revenue_id=?",(rid,)).fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE action='DELETE_WITH_LINKS' AND object_id=?",(rid,)).fetchone()[0],1)
        self.assertTrue(list(self.backups.glob('*.sqlite')))
    def test_delete_expense_removes_linked_journal(self):
        with db.get_connection(self.path) as c: cat=c.execute('SELECT category_id,expense_account_code FROM expense_categories').fetchone()
        eid=db.add_expense({'expense_date':'2026-06-11','category_id':cat['category_id'],'description':'اختبار','amount':25,'cash_amount':25,'expense_account_code':cat['expense_account_code']},None,self.path)
        db.delete_financial_source('EXPENSE',eid,None,self.path)
        with db.get_connection(self.path) as c:
            self.assertIsNone(c.execute('SELECT 1 FROM expenses WHERE expense_id=?',(eid,)).fetchone())
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='EXPENSE' AND reference_id=?",(eid,)).fetchone()[0],0)
    def test_closed_period_blocks_delete_without_removing_source(self):
        with db.get_connection(self.path) as c: aid=c.execute('SELECT activity_id FROM activities').fetchone()[0]
        rid=db.add_revenue({'revenue_date':'2026-06-11','activity_id':aid,'total_amount':10,'cash_amount':10,'revenue_account_code':'402'},None,self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO accounting_periods(date_from,date_to,status) VALUES('2026-06-01','2026-06-30','CLOSED')"); c.commit()
        with self.assertRaisesRegex(ValueError,'مقفلة'):
            db.delete_financial_source('REVENUE',rid,None,self.path)
        with db.get_connection(self.path) as c: self.assertIsNotNone(c.execute('SELECT 1 FROM revenues WHERE revenue_id=?',(rid,)).fetchone())
    def test_reservation_linked_revenue_is_protected(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO reservations(reservation_date,participants,total_amount) VALUES('2026-06-11',1,10)")
            reservation=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            aid=c.execute('SELECT activity_id FROM activities').fetchone()[0]; c.commit()
        rid=db.add_revenue({'revenue_date':'2026-06-11','activity_id':aid,'total_amount':10,'cash_amount':10,'revenue_account_code':'402','reservation_id':reservation},None,self.path)
        with self.assertRaisesRegex(ValueError,'مرتبط بحجز'):
            db.delete_financial_source('REVENUE',rid,None,self.path)

if __name__=='__main__': unittest.main()
