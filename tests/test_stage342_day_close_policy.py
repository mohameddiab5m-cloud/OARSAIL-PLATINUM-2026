import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage342DayClosePolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage342.sqlite'
        db.initialize(self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_rowing_session_rates_do_not_block_day_close_or_claim_missing_journal(self):
        with db.get_connection(self.path) as c:
            captain=c.execute("INSERT INTO captains(captain_name) VALUES('كابتن اختبار الإقفال')").lastrowid
            boat=c.execute("INSERT INTO boats(boat_code,boat_name,participant_capacity) VALUES('S342','قارب اختبار',4)").lastrowid
        from security_adapter import create_first_admin
        with db.get_connection(self.path) as c:
            create_first_admin(c,'stage342_admin','مدير اختبار','Stage342#SecurePass')
            user=c.execute("SELECT user_id FROM users WHERE username='stage342_admin'").fetchone()[0]
        db.add_rowing_session({'session_date':'2026-11-15','start_time':'16:00','end_time':'17:00','boat_id':boat,'captain_id':captain,'participants':['متدرب 1','متدرب 2']},user,self.path)
        result=db.get_day_close_readiness('2026-11-15',self.path)
        self.assertTrue(result['ready'])
        self.assertEqual(result['missing_rowing_wages'],[])
        self.assertTrue(db.assert_day_close_ready('2026-11-15',self.path))
    def test_close_error_does_not_claim_rowing_wage_journals_are_required(self):
        source=(ROOT/'src'/'database.py').read_text(encoding='utf-8')
        close_block=source.split('def close_accounting_period_checked',1)[1].split('\ndef ',1)[0]
        self.assertNotIn('جلسات تجديف بلا قيد أجر',close_block)
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('ريت التجديف تشغيلي فقط ولا يتطلب قيد أجر',app)

if __name__=='__main__': unittest.main()
