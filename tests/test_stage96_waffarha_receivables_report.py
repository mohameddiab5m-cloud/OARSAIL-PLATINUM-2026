import os, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage96WaffarhaReceivablesReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "waffarha.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('tester','Test User','00','00','admin')")
            self.user_id = c.execute("SELECT user_id FROM users WHERE username='tester'").fetchone()[0]

    def tearDown(self):
        self.tmp.cleanup()

    def test_waffarha_institutional_service_applies_fixed_ten_percent(self):
        sid = db.add_institutional_service({
            "platform_code":"WAFFARHA", "service_date":"2026-11-10", "external_reference":"W-10",
            "description":"خدمة وفرها", "gross_amount":1000, "commission_amount":0
        }, self.user_id, self.path)
        with db.get_connection(self.path) as c:
            row=c.execute("SELECT gross_amount,commission_amount,receivable_amount FROM institutional_services WHERE service_id=?",(sid,)).fetchone()
        self.assertEqual(tuple(row),(1000.0,100.0,900.0))

    def test_report_combines_legacy_and_institutional_and_applies_collections_once(self):
        with db.get_connection(self.path) as c:
            activity=c.execute("SELECT activity_id FROM activities ORDER BY activity_id LIMIT 1").fetchone()[0]
            cur=c.execute("""INSERT INTO revenues(revenue_date,activity_id,description,customer_name,total_amount,
                cash_amount,bank_amount,vodafone_amount,waffarha_amount,revenue_account_code,waffarha_commission_amount,waffarha_receivable_amount)
                VALUES('2026-11-05',?,?,?,?,0,0,0,100,'401',10,90)""",(activity,"Legacy Waffarha","عميل",100))
            rid=cur.lastrowid
        db.add_waffarha_collection({"revenue_id":rid,"collection_date":"2026-11-12","amount":40,"bank_account_code":"102"},self.user_id,self.path)
        sid=db.add_institutional_service({"platform_code":"WAFFARHA","service_date":"2026-11-08","external_reference":"W-2",
            "description":"منصة","gross_amount":200,"commission_amount":0},self.user_id,self.path)
        db.add_institutional_collection({"service_id":sid,"collection_date":"2026-11-14","amount":90,"bank_account_code":"102"},self.user_id,self.path)
        report=db.waffarha_receivables_report("2026-11-01","2026-11-30",self.path)
        self.assertEqual(len(report["services"]),2)
        self.assertAlmostEqual(report["gross_services"],300)
        self.assertAlmostEqual(report["commission"],30)
        self.assertAlmostEqual(report["net_receivable"],270)
        self.assertAlmostEqual(report["collected"],130)
        self.assertAlmostEqual(report["outstanding"],140)
        self.assertEqual(len(report["collections"]),2)

    def test_report_rejects_reversed_dates(self):
        with self.assertRaises(ValueError):
            db.waffarha_receivables_report("2026-11-30","2026-11-01",self.path)

    def test_ui_exposes_report_and_both_exports(self):
        app=(ROOT / "src" / "app.py").read_text(encoding="utf-8")
        self.assertIn("تقرير مستحقات وفرها",app)
        self.assertIn("تصدير الخدمات Excel",app)
        self.assertIn("طباعة / PDF للتحصيلات",app)

if __name__ == "__main__": unittest.main()
