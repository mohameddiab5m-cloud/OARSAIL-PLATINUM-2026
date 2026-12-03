import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage297RefundWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "refunds.sqlite"
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as conn:
            security.create_first_admin(conn, "stage297_admin", "مدير الاختبار", "Stage297Pass#2026Strong")
            self.user_id = conn.execute("SELECT user_id FROM users WHERE username=?", ("stage297_admin",)).fetchone()[0]
            activity = conn.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
            plan = conn.execute("SELECT plan_id FROM subscription_plans ORDER BY plan_id LIMIT 1").fetchone()
        self.activity_id = activity["activity_id"]
        self.revenue_account = activity["revenue_account_code"]
        self.plan_id = plan["plan_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_source_picker_lists_only_collected_unreturned_balance(self):
        revenue_id = db.add_revenue({"revenue_date":"2026-11-01","activity_id":self.activity_id,
            "description":"تحصيل كاياك","customer_name":"عميل تجريبي","total_amount":100,
            "cash_amount":100,"bank_amount":0,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":self.revenue_account},self.user_id,self.path)
        db.add_refund({"refund_date":"2026-11-02","source_type":"REVENUE","source_id":revenue_id,
            "amount":35,"payment_account_code":"101","reason":"استرداد جزئي"},self.user_id,self.path)
        sources=db.get_refund_sources(self.path)
        row=next(x for x in sources if x["source_type"]=="REVENUE" and x["source_id"]==revenue_id)
        self.assertEqual(row["collected_amount"],100)
        self.assertEqual(row["refunded_amount"],35)
        self.assertEqual(row["remaining_amount"],65)

    def test_subscription_refund_source_is_available_and_fully_refundable(self):
        sale_id=db.add_subscription({"sale_date":"2026-11-01","plan_id":self.plan_id,
            "customer_name":"متدرب تجريبي","amount":200,"payment_method":"Cash"},self.user_id,self.path)
        row=next(x for x in db.get_refund_sources(self.path) if x["source_type"]=="SUBSCRIPTION" and x["source_id"]==sale_id)
        self.assertEqual(row["remaining_amount"],200)
        db.add_refund({"refund_date":"2026-11-02","source_type":"SUBSCRIPTION","source_id":sale_id,
            "amount":200,"payment_account_code":"101","reason":"استرداد كامل"},self.user_id,self.path)
        self.assertFalse(any(x["source_type"]=="SUBSCRIPTION" and x["source_id"]==sale_id for x in db.get_refund_sources(self.path)))

    def test_refund_journal_uses_contra_revenue_and_selected_cash_account(self):
        revenue_id=db.add_revenue({"revenue_date":"2026-11-01","activity_id":self.activity_id,
            "description":"إيراد","customer_name":"عميل","total_amount":90,"cash_amount":0,
            "bank_amount":90,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":self.revenue_account},self.user_id,self.path)
        refund_id=db.add_refund({"refund_date":"2026-11-02","source_type":"REVENUE","source_id":revenue_id,
            "amount":40,"payment_account_code":"102","reason":"استرداد جزئي"},self.user_id,self.path)
        with db.get_connection(self.path) as conn:
            journal=conn.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='REFUND' AND reference_id=?",(refund_id,)).fetchone()
            lines={r["account_code"]:(r["debit"],r["credit"]) for r in conn.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?",(journal["journal_id"],))}
        self.assertEqual(lines["408"],(40,0))
        self.assertEqual(lines["102"],(0,40))

    def test_ui_uses_actual_source_labels_and_amount_remaining(self):
        app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
        block=app[app.index("    def add_refund(self):"):app.index("    def add_asset(self):")]
        self.assertIn("db.get_refund_sources()",block)
        self.assertIn("العملية الأصلية (اكتب أو الصق اسمها أو رقمها)",block)
        self.assertIn("المبلغ يتجاوز المتبقي القابل للاسترداد",block)
        self.assertIn("parse_user_date",block)
        self.assertIn("تاريخ الإيراد الفعلي",block)
        self.assertIn('("source","العملية الأصلية (اكتب أو الصق اسمها أو رقمها)","text"',block)
        self.assertIn("self.authorize(\"journals\", \"create\", show_message=False)",block)


if __name__ == "__main__":
    unittest.main()


def test_refund_stores_actual_revenue_date_separately_from_refund_date():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"refund_actual_date.sqlite"
        db.initialize(path)
        import security_adapter as security
        with db.get_connection(path) as conn:
            security.create_first_admin(conn,"date_admin","مدير الاختبار","RefundDate#2026Strong")
            uid=conn.execute("SELECT user_id FROM users WHERE username='date_admin'").fetchone()[0]
            activity=conn.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
        rid=db.add_revenue({"revenue_date":"2026-11-10","activity_id":activity["activity_id"],
            "description":"إيراد اختبار","customer_name":"عميل","total_amount":50,"cash_amount":50,
            "bank_amount":0,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":activity["revenue_account_code"]},uid,path)
        refund=db.add_refund({"refund_date":"2026-11-30","source_revenue_date":"2026-11-10",
            "source_type":"REVENUE","source_id":rid,"amount":10,"payment_account_code":"101"},uid,path)
        with db.get_connection(path) as conn:
            row=conn.execute("SELECT refund_date,source_revenue_date,reason FROM refunds WHERE refund_id=?",(refund,)).fetchone()
        assert row["refund_date"]=="2026-11-30"
        assert row["source_revenue_date"]=="2026-11-10"
        assert row["reason"] in ("","مردودات إيرادات")
