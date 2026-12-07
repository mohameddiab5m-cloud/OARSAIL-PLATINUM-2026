import importlib.util
import tempfile
import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
spec = importlib.util.spec_from_file_location("academy_database_stage73", ROOT / "src" / "database.py")
db = importlib.util.module_from_spec(spec)
spec.loader.exec_module(db)

class Stage73SuppliersAndPlatformReceivablesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "stage73.sqlite"
        db.initialize(self.path)
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO users(username,full_name,salt,password_hash,role) VALUES('tester','Test User','00','00','admin')")
            self.user_id = c.execute("SELECT user_id FROM users WHERE username='tester'").fetchone()[0]

    def tearDown(self):
        self.tmp.cleanup()

    def test_supplier_registry_and_expense_link_field_exist(self):
        sid = db.add_supplier({"supplier_name":"مورد تجريبي","phone":"01000000000"}, self.user_id, self.path)
        self.assertGreater(sid, 0)
        self.assertEqual(db.list_suppliers(path=self.path)[0]["supplier_name"], "مورد تجريبي")
        with db.get_connection(self.path) as c:
            self.assertIn("supplier_id", {r[1] for r in c.execute("PRAGMA table_info(expenses)")})

    def test_talabat_and_tribs_services_post_balanced_receivables_and_partial_collections(self):
        for platform, receivable_code, deferred_code, revenue_code in (("TALABAT","211","213","409"),("TRIBS","212","214","410")):
            service_id = db.add_institutional_service({
                "platform_code":platform,"service_date":"2026-11-17","external_reference":"REF-"+platform,
                "description":"خدمة تجريبية","gross_amount":1000,"commission_amount":100
            }, self.user_id, self.path)
            collection_id = db.add_institutional_collection({
                "service_id":service_id,"collection_date":"2026-11-17","amount":400,
                "bank_account_code":"102","transfer_reference":"TR-001"
            }, self.user_id, self.path)
            self.assertGreater(collection_id, 0)
            with db.get_connection(self.path) as c:
                service = c.execute("SELECT * FROM institutional_services WHERE service_id=?",(service_id,)).fetchone()
                self.assertEqual(service["receivable_amount"],900)
                self.assertEqual(c.execute("SELECT COALESCE(SUM(amount),0) FROM institutional_collections WHERE service_id=?",(service_id,)).fetchone()[0],400)
                rows=c.execute("""SELECT l.account_code,SUM(l.debit) debit,SUM(l.credit) credit
                    FROM journal_lines l JOIN journal_entries j USING(journal_id)
                    WHERE j.reference_id IN (?,?) GROUP BY l.account_code""",(service_id,collection_id)).fetchall()
                totals={r["account_code"]:(round(r["debit"],2),round(r["credit"],2)) for r in rows}
                self.assertEqual(totals[receivable_code],(900.0,400.0))
                self.assertEqual(totals[deferred_code],(round(400*1000/900,2),1000.0))
                self.assertEqual(totals[revenue_code],(0.0,round(400*1000/900,2)))
                self.assertEqual(totals["6201"],(100.0,0.0))
                journal_totals=c.execute("""SELECT SUM(l.debit),SUM(l.credit) FROM journal_lines l
                    JOIN journal_entries j USING(journal_id) WHERE j.reference_id IN (?,?)""",(service_id,collection_id)).fetchone()
                self.assertAlmostEqual(journal_totals[0],journal_totals[1],places=2)
            with self.assertRaises(ValueError):
                db.add_institutional_collection({"service_id":service_id,"collection_date":"2026-11-17","amount":501,"bank_account_code":"102"},self.user_id,self.path)


    def test_supplier_and_platform_pages_are_wired_to_navigation_and_permissions(self):
        app=(ROOT / "src" / "app.py").read_text(encoding="utf-8")
        security=(ROOT / "src" / "security_adapter.py").read_text(encoding="utf-8")
        self.assertIn('"suppliers":"suppliers"', app)
        self.assertIn('"platform_services":"waffarha"', app)
        self.assertIn('("سجل الموردين","suppliers","suppliers")', app)
        self.assertIn('("مستحقات المنصات (طلبات وTribs)","waffarha","platform_services")', app)
        self.assertIn('"suppliers":{"view","create","edit"}', security)

    def test_duplicate_external_platform_reference_is_rejected(self):
        data={"platform_code":"TALABAT","service_date":"2026-11-17","external_reference":"DUP-1","description":"خدمة","gross_amount":100,"commission_amount":0}
        db.add_institutional_service(data,self.user_id,self.path)
        with self.assertRaises(ValueError): db.add_institutional_service(data,self.user_id,self.path)

if __name__ == "__main__": unittest.main()
