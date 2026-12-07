import os, sys, tempfile, shutil, csv, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class Stage285AdvancedReportsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db_path=str(Path(self.tmp.name)/'test.sqlite')
        shutil.copy2(ROOT/'seed'/'OarSailPro.sqlite',self.db_path)
        db.initialize(self.db_path)
        self.user_id=None

    def tearDown(self):
        self.tmp.cleanup()

    def test_equity_changes_from_posted_journal(self):
        db.add_manual_journal({"journal_date":"2026-11-01","description":"رأس مال اختبار",
            "account_1":"101","debit_1":2000,"account_2":"3000","credit_2":2000},None,self.db_path)
        r=db.equity_changes_report("2026-11-01","2026-11-30",self.db_path)
        self.assertEqual(r["period_credits"],2000)
        self.assertEqual(r["closing_equity_before_profit"],2000)

    def test_asset_depreciation_posted_once(self):
        asset=db.register_fixed_asset({"asset_code":"AST-T","asset_name":"أصل اختبار","quantity":1,
            "acquisition_date":"2026-01-01","acquisition_cost":12000,"useful_life_months":12,
            "asset_account_code":"1501","depreciation_account_code":"1591",
            "depreciation_expense_account_code":"5600","residual_value":0,
            "posting_mode":"POST","payment_account_code":"101","depreciation_start_date":"2026-01-01"},None,self.db_path)
        self.assertTrue(asset["acquisition_posted"])
        report=db.fixed_asset_depreciation_report("2026-11-01","2026-11-30",self.db_path)
        self.assertEqual(report["total_period_depreciation"],1000)
        first=db.post_fixed_asset_depreciation_period("2026-11-01","2026-11-30",None,self.db_path)
        second=db.post_fixed_asset_depreciation_period("2026-11-01","2026-11-30",None,self.db_path)
        self.assertEqual(len(first["posted"]),1)
        self.assertEqual(len(second["posted"]),0)
        with db.get_connection(self.db_path) as c:
            row=c.execute("SELECT COUNT(*) FROM asset_depreciation_runs").fetchone()[0]
            self.assertEqual(row,1)

    def test_inventory_weighted_average_movements(self):
        eid=db.add_inventory_item({"equipment_name":"مخزون اختبار","unit":"قطعة"},None,self.db_path)
        db.post_inventory_opening_balance(eid,"2026-11-01",5,10,None,self.db_path)
        db.add_inventory_movement({"equipment_id":eid,"movement_type":"IN","movement_date":"2026-11-02","quantity":3,"unit_cost":20,"source_account_code":"101"},None,self.db_path)
        db.add_inventory_movement({"equipment_id":eid,"movement_type":"OUT","movement_date":"2026-11-03","quantity":2,"expense_account_code":"5200"},None,self.db_path)
        r=db.inventory_valuation_report("2026-11-01","2026-11-30",self.db_path)
        item=next(x for x in r["rows"] if x["equipment_id"]==eid)
        self.assertEqual(item["quantity"],6)
        self.assertAlmostEqual(item["stock_value"],82.5,places=2)
        self.assertEqual(len([x for x in r["movements"] if x["equipment_name"]=='مخزون اختبار']),3)

    def test_vat_reclassification_and_report(self):
        with db.get_connection(self.db_path) as c:
            aid=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' LIMIT 1").fetchone()[0]
            cur=c.execute("INSERT INTO revenues(revenue_date,activity_id,description,customer_name,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-04',?,'بيع خاضع','عميل اختبار',1150,1150,'402')",(aid,))
            rid=cur.lastrowid
            db.post_journal(c,'2026-11-04','REVENUE',rid,'إيراد اختبار', [('101',1150,0),('402',0,1150)])
        rec=db.register_vat_document({"source_type":"REVENUE","source_id":rid,"tax_date":"2026-11-04","invoice_number":"VAT-1","party_name":"عميل اختبار","taxable_amount":1000,"tax_rate":15,"tax_amount":150,"total_amount":1150},None,self.db_path)
        report=db.vat_summary_report("2026-11-01","2026-11-30",self.db_path)
        self.assertEqual(rec["tax_amount"],150)
        self.assertEqual(report["output_tax"],150)

    def test_bank_statement_csv_import_auto_match(self):
        with db.get_connection(self.db_path) as c:
            jid=db.post_journal(c,'2026-11-05','TEST_BANK',None,'إيداع بنك', [('102',500,0),('402',0,500)])
        csv_path=Path(self.tmp.name)/'bank.csv'
        with open(csv_path,'w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['date','description','reference','amount','direction']);w.writeheader()
            w.writerow({'date':'2026-11-05','description':'إيداع','reference':'R1','amount':'500','direction':'CREDIT'})
        imported=db.import_bank_statement_csv(str(csv_path),'102',None,self.db_path)
        report=db.bank_reconciliation_report('102','2026-11-01','2026-11-30',self.db_path)
        self.assertEqual(imported['inserted'],1)
        self.assertEqual(report['matched_count'],1)
        self.assertEqual(report['difference'],0)

    def test_payables_aging_allocates_fifo_and_due_date(self):
        with db.get_connection(self.db_path) as c:
            supplier=c.execute("INSERT INTO suppliers(supplier_name) VALUES('مورد اختبار')").lastrowid
        pa=db.create_party_account({"party_type":"SUPPLIER","party_id":supplier,"party_name":"مورد اختبار","account_code":"29991","account_name":"مورد اختبار دائن","account_type":"LIABILITY"},None,self.db_path)
        db.record_party_transaction({"party_account_id":pa,"transaction_date":"2026-10-01","due_date":"2026-10-10","transaction_kind":"PARTY_CREDIT","amount":1000,"offset_account_code":"5200"},None,self.db_path)
        db.record_party_transaction({"party_account_id":pa,"transaction_date":"2026-11-01","due_date":"2026-11-01","transaction_kind":"PAYMENT","amount":400,"offset_account_code":"101"},None,self.db_path)
        report=db.accounts_payable_aging_report("2026-11-29",None,self.db_path)
        row=next(x for x in report['rows'] if x['party_account_id']==pa)
        self.assertEqual(row['total_due'],600)
        self.assertEqual(row['31-60 يومًا'],600)

if __name__=='__main__':
    unittest.main()
