import sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage78Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/"stage78.sqlite"; db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c: security.create_first_admin(c,"stage78_admin","مدير الاختبار","TestPass#2026Strong")
    def tearDown(self): self.tmp.cleanup()
    def test_transfer_fee_is_expense_and_transfer_is_balanced(self):
        db.add_manual_journal({"journal_date":"2026-11-01","description":"رصيد افتتاحي",
            "account_1":"101","debit_1":1500,"credit_1":0,"account_2":"204","debit_2":0,"credit_2":1500},1,self.path)
        tid=db.add_transfer({"transfer_date":"2026-11-02","from_account_code":"101","to_account_code":"102",
            "amount":1000,"fee_amount":20,"fee_account_code":"6200","description":"إيداع بنكي"},1,self.path)
        with db.get_connection(self.path) as c:
            tr=c.execute("SELECT * FROM account_transfers WHERE transfer_id=?",(tid,)).fetchone()
            self.assertEqual(tr["fee_amount"],20)
            lines=c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=(SELECT journal_id FROM journal_entries WHERE transaction_type='TRANSFER' AND reference_id=?)",(tid,)).fetchall()
            self.assertEqual(round(sum(x["debit"] for x in lines),2),1000)
            self.assertEqual(round(sum(x["credit"] for x in lines),2),1000)
            self.assertTrue(any(x["account_code"]=="102" and x["debit"]==980 for x in lines))
            self.assertTrue(any(x["account_code"]=="6200" and x["debit"]==20 for x in lines))
    def test_ui_has_export_and_print_controls(self):
        app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
        self.assertIn("تصدير Excel",app); self.assertIn("طباعة / حفظ PDF",app)
        self.assertIn("def export_treeview_xlsx",app); self.assertIn("def print_treeview",app)
    def test_transfer_fee_migration_is_additive(self):
        with db.get_connection(self.path) as c:
            cols={r[1] for r in c.execute("PRAGMA table_info(account_transfers)")}
        self.assertTrue({"fee_amount","fee_account_code"}.issubset(cols))

if __name__=="__main__": unittest.main()
