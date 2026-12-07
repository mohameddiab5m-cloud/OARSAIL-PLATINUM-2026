import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security

class Stage356TransportCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'test.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,'admin356','مدير الاختبار','Stage356Strong#2026')
            self.uid=c.execute("SELECT user_id FROM users WHERE username='admin356'").fetchone()[0]
    def tearDown(self): self.tmp.cleanup()
    def add(self):
        return db.add_transport_allowance({'allowance_type':'بدل مواصلات','beneficiary_name':'أحمد عتيق',
            'allowance_date':'2026-11-20','reason':'مهمة عمل','amount':100,'payment_account_code':'101'},self.uid,self.path)
    def test_cancel_deactivates_original_journal_and_keeps_original_detail(self):
        added=self.add()
        result=db.cancel_transport_allowance(added['transport_id'],'2026-11-21','تسجيل مكرر بالخطأ',self.uid,self.path)
        self.assertEqual(result['original_journal_id'],added['journal_id'])
        with db.get_connection(self.path) as c:
            detail=c.execute('SELECT status,cancellation_journal_id FROM transport_allowance_details WHERE transport_id=?',(added['transport_id'],)).fetchone()
            original=c.execute('SELECT is_posted FROM journal_entries WHERE journal_id=?',(added['journal_id'],)).fetchone()
            reversal_count=c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='REVERSAL'").fetchone()[0]
        self.assertEqual(detail['status'],'CANCELLED')
        self.assertIsNone(detail['cancellation_journal_id'])
        self.assertEqual(original['is_posted'],0)
        self.assertIsNone(result['reversal_journal_id'])
        self.assertEqual(reversal_count,0)
    def test_cancelled_allowance_is_excluded_from_active_summary(self):
        added=self.add(); db.cancel_transport_allowance(added['transport_id'],'2026-11-21','تصحيح',self.uid,self.path)
        summary=db.transport_allowance_summary('2026-11-01','2026-11-30',self.path)
        self.assertEqual(summary['total_amount'],0)
        self.assertEqual(summary['transaction_count'],0)
    def test_duplicate_cancellation_is_rejected(self):
        added=self.add(); db.cancel_transport_allowance(added['transport_id'],'2026-11-21','تصحيح',self.uid,self.path)
        with self.assertRaisesRegex(ValueError,'سبق إلغاؤها'):
            db.cancel_transport_allowance(added['transport_id'],'2026-11-22','إلغاء آخر',self.uid,self.path)
    def test_cancellation_requires_reason(self):
        added=self.add()
        with self.assertRaisesRegex(ValueError,'سبب إلغاء'):
            db.cancel_transport_allowance(added['transport_id'],'2026-11-21','',self.uid,self.path)
    def test_owner_statement_preview_uses_actual_boat_days(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn("owner_boat_days=sum(int(b.get('operating_days') or 0)",source)
        self.assertIn("fleet_boat_days=int(period_summary.get('total_operating_boat_days') or 0)",source)
        self.assertIn("owner_boat_days/fleet_boat_days",source)

    def test_ui_exposes_reversal_not_delete(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('إلغاء العملية المحددة',source)
        self.assertIn('cancel_transport_allowance',source)

if __name__=='__main__': unittest.main()
