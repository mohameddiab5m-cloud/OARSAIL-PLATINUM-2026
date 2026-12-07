import tempfile
import unittest
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage392CaptainAdvanceReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'stage392.sqlite'
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'stage392_admin','مدير اختبار','Stage392#SecurePass')
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage392_admin'").fetchone()[0]
            c.execute("INSERT INTO captains(captain_name,is_active) VALUES('كابتن اختبار السلف',1)")
    def tearDown(self): self.tmp.cleanup()
    def test_captain_advance_appears_automatically_in_period_wage_report(self):
        db.add_staff_advance({'advance_date':'2026-11-12','beneficiary_type':'كابتن',
            'beneficiary_name':'كابتن اختبار السلف','amount':750,
            'payment_account_code':'101','notes':'سلفة اختبار'},self.user,self.path)
        report=db.all_wages_period_report('2026-11-01','2026-11-30',self.path)
        row=next(x for x in report['captains'] if x['captain_name']=='كابتن اختبار السلف')
        self.assertEqual(row['advance_amount'],750)
        self.assertEqual(row['net_remaining_after_advances'],0)
    def test_advance_outside_selected_period_is_not_deducted(self):
        db.add_staff_advance({'advance_date':'2026-10-12','beneficiary_type':'كابتن',
            'beneficiary_name':'كابتن اختبار السلف','amount':750,
            'payment_account_code':'101'},self.user,self.path)
        report=db.all_wages_period_report('2026-11-01','2026-11-30',self.path)
        self.assertFalse(any(x['captain_name']=='كابتن اختبار السلف' for x in report['captains']))

if __name__=='__main__': unittest.main()
