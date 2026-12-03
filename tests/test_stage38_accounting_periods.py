import sys, tempfile, unittest, sqlite3
from contextlib import closing
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import database

class Stage38AccountingPeriodsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.db=Path(self.tmp.name)/'test.sqlite'
        database.initialize(self.db)
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('tester','مستخدم اختبار','s','h','admin')")
            c.commit(); self.uid=c.execute("SELECT user_id FROM users WHERE username='tester'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def test_close_and_status(self):
        pid=database.close_accounting_period('2026-06-11','2026-06-30',self.uid,'إقفال يونيو',self.db)
        self.assertGreater(pid,0); self.assertEqual(database.accounting_period_status('2026-06-20',self.db)['status'],'CLOSED')
    def test_overlap_rejected(self):
        database.close_accounting_period('2026-06-11','2026-06-30',self.uid,path=self.db)
        with self.assertRaises(ValueError): database.close_accounting_period('2026-06-20','2026-07-05',self.uid,path=self.db)
    def test_reopen_requires_reason_and_audits(self):
        pid=database.close_accounting_period('2026-06-11','2026-06-30',self.uid,path=self.db)
        with self.assertRaises(ValueError): database.reopen_accounting_period(pid,self.uid,'',self.db)
        database.reopen_accounting_period(pid,self.uid,'تصحيح قيد',self.db)
        self.assertEqual(database.accounting_period_status('2026-06-20',self.db)['status'],'OPEN')
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM audit_log WHERE object_type='accounting_periods'").fetchone()[0],2)
    def test_invalid_date_range_rejected(self):
        with self.assertRaises(ValueError): database.close_accounting_period('2026-07-01','2026-06-30',self.uid,path=self.db)

if __name__=='__main__': unittest.main()
