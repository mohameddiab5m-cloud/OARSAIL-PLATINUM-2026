import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")

class Stage150SubscriptionValidityTests(unittest.TestCase):
    def test_subscription_register_exposes_session_balance_and_expiry(self):
        block=APP[APP.index('elif kind=="subscriptions":'):APP.index('elif kind=="expenses":')]
        for field in ("sessions_count","sessions_used","sessions_remaining","expiry_date"):
            self.assertIn(field,block)

    def test_attendance_selector_excludes_expired_and_consumed_subscriptions(self):
        block=APP[APP.index("def add_attendance(self):"):APP.index("def show_journal_lines",APP.index("def add_attendance(self):"))]
        self.assertIn("s.sessions_used<p.sessions_count",block)
        self.assertIn("date(s.expiry_date)>=date('now')",block)
        self.assertIn("ORDER BY date(s.sale_date) DESC,s.sale_id DESC",block)

    def test_attendance_validates_sale_date_expiry_and_rechecks_inside_transaction(self):
        block=APP[APP.index("def add_attendance(self):"):APP.index("def show_journal_lines",APP.index("def add_attendance(self):"))]
        self.assertIn('parse_user_date(v["date"],"تاريخ الجلسة").isoformat()',block)
        self.assertIn("attendance_day>s[\"expiry_date\"]",block)
        self.assertIn("attendance_day<s[\"sale_date\"]",block)
        self.assertIn('c.execute("BEGIN IMMEDIATE")',block)
        self.assertIn("current[\"sessions_used\"]+1",block)

if __name__=="__main__": unittest.main()
