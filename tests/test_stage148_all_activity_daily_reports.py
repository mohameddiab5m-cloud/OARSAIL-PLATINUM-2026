import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage148AllActivityDailyReports(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"stage148.sqlite"
        db.initialize(self.path)
        from security_adapter import create_first_admin
        with db.get_connection(self.path) as c:
            create_first_admin(c,"stage148_admin","مدير الاختبار","Test#Pass148Strong")
            self.user=c.execute("SELECT user_id FROM users WHERE username='stage148_admin'").fetchone()[0]
            self.activities={r["activity_name"].upper():r["activity_id"] for r in c.execute("SELECT activity_id,activity_name FROM activities")}
            self.lanch=self.activities["LANCH"]
            self.erg=self.activities["ERGOMETER"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_lanch_daily_report_deducts_direct_maintenance_and_fuel(self):
        db.add_revenue({"revenue_date":"2026-11-10","activity_id":self.lanch,
            "description":"إيراد رحلة لنش","customer_name":"عميل","total_amount":1000,"cash_amount":1000},self.user,self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code,created_by) VALUES(?,?,?,?,?,?,?)",
                ("2026-11-10",self.lanch,"بنزين اللنش",200,200,"6200",self.user))
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code,created_by) VALUES(?,?,?,?,?,?,?)",
                ("2026-11-10",self.lanch,"مصنعية صيانة",100,100,"6200",self.user))
        report=db.daily_activity_net_report("LANCH","2026-11-01","2026-11-30",self.path)
        self.assertEqual(report["totals"]["revenue"],1000)
        self.assertEqual(report["totals"]["operating_expenses"],300)
        self.assertEqual(report["totals"]["net_revenue"],700)

    def test_ergometer_daily_report_deducts_battery_expense(self):
        db.add_revenue({"revenue_date":"2026-11-11","activity_id":self.erg,
            "description":"إيراد إرغوميتر","customer_name":"عميل","total_amount":300,"cash_amount":300},self.user,self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code,created_by) VALUES(?,?,?,?,?,?,?)",
                ("2026-11-11",self.erg,"بطارية عداد",50,50,"6200",self.user))
        report=db.daily_activity_net_report("ERGOMETER","2026-11-01","2026-11-30",self.path)
        self.assertEqual(report["totals"]["revenue"],300)
        self.assertEqual(report["totals"]["operating_expenses"],50)
        self.assertEqual(report["totals"]["net_revenue"],250)

    def test_shared_costs_are_not_allocated_to_activity(self):
        db.add_revenue({"revenue_date":"2026-11-12","activity_id":self.lanch,
            "description":"إيراد لنش","customer_name":"عميل","total_amount":400,"cash_amount":400},self.user,self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code,created_by) VALUES(?,?,?,?,?,?,?)",
                ("2026-11-12",None,"مصروف إداري مشترك",75,75,"6200",self.user))
        report=db.daily_activity_net_report("LANCH","2026-11-01","2026-11-30",self.path)
        self.assertEqual(report["totals"]["operating_expenses"],0)
        self.assertEqual(report["totals"]["net_revenue"],400)

    def test_activity_daily_reports_are_available_in_selector(self):
        source=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
        for label in ("تقرير اللنش اليومي","تقرير الإرغوميتر اليومي","تقرير SUP اليومي","تقرير اليوجا اليومي"):
            self.assertIn(label,source)
        self.assertIn('"LANCH"',source)
        self.assertIn('"ERGOMETER"',source)


if __name__=="__main__":
    unittest.main()
