import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class TransferJournalReconciliationStage108Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'stage108.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO account_transfers(transfer_date,from_account_code,to_account_code,amount,description) VALUES('2026-11-01','101','102',100,'تحويل مطابق')")
            self.good=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            db.post_journal(c,'2026-11-01','TRANSFER',self.good,'تحويل مطابق',[('102',100,0),('101',0,100)])
            c.execute("INSERT INTO account_transfers(transfer_date,from_account_code,to_account_code,amount,description) VALUES('2026-11-02','101','102',50,'بلا قيد')")
            self.missing=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            c.execute("INSERT INTO account_transfers(transfer_date,from_account_code,to_account_code,amount,description) VALUES('2026-11-03','101','102',25,'مكرر')")
            self.duplicate=c.execute('SELECT last_insert_rowid()').fetchone()[0]
            db.post_journal(c,'2026-11-03','TRANSFER',self.duplicate,'قيد أول',[('102',25,0),('101',0,25)])
            db.post_journal(c,'2026-11-03','TRANSFER',self.duplicate,'قيد ثان',[('102',25,0),('101',0,25)])
    def tearDown(self): self.tmp.cleanup()
    def test_detects_matched_transfer(self):
        r=db.account_transfer_journal_reconciliation('2026-11-01','2026-11-01',self.path)
        self.assertEqual(r['total'],1); self.assertEqual(r['matched'],1); self.assertEqual(r['mismatched'],0)
        self.assertEqual(r['transfers'][0]['status'],'مطابق')
    def test_detects_missing_and_duplicate_journals(self):
        r=db.account_transfer_journal_reconciliation('2026-11-02','2026-11-03',self.path)
        self.assertEqual(r['mismatched'],2)
        self.assertIn('لا يوجد قيد مرتبط',r['transfers'][0]['issues'])
        self.assertIn('أكثر من قيد مرتبط',r['transfers'][1]['issues'])
    def test_detects_balanced_journal_posted_to_wrong_accounts(self):
        with db.get_connection(self.path) as c:
            jid=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='TRANSFER' AND reference_id=?",(self.good,)).fetchone()[0]
            # Keep the journal balanced and the total unchanged, but divert both sides.
            c.execute("UPDATE journal_lines SET account_code='103' WHERE journal_id=? AND account_code='102'",(jid,))
            c.execute("UPDATE journal_lines SET account_code='104' WHERE journal_id=? AND account_code='101'",(jid,))
        r=db.account_transfer_journal_reconciliation('2026-11-01','2026-11-01',self.path)
        self.assertEqual(r['mismatched'],1)
        self.assertIn('لا تطابق تفاصيل التحويل',r['transfers'][0]['issues'])

    def test_rejects_invalid_period(self):
        with self.assertRaises(ValueError): db.account_transfer_journal_reconciliation('2026-11-04','2026-11-01',self.path)
    def test_ui_includes_transfer_reconciliation_and_excel_sheet(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('db.account_transfer_journal_reconciliation',source)
        self.assertIn('مطابقة التحويلات',source)
        self.assertIn('transfer_reconciliation = db.account_transfer_journal_reconciliation(d1, d2)',source)

if __name__=='__main__': unittest.main()
