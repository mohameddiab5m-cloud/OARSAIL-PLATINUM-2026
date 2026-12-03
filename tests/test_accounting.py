
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import database as db

class AccountingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.sqlite"
        db.initialize(self.path)
        import security_adapter as security
        with db.get_connection(self.path) as c:
            security.create_first_admin(c,"test_admin","مدير الاختبار","TestPass#2026Strong")
            c.execute("INSERT INTO captains(captain_name) VALUES('اختبار كابتن')")
            self.cap=c.execute("SELECT captain_id FROM captains").fetchone()[0]
            self.activity=c.execute("SELECT activity_id,revenue_account_code FROM activities WHERE activity_name='KAYAKING'").fetchone()
            self.category=c.execute("SELECT category_id,expense_account_code FROM expense_categories WHERE category_name='مصروفات تشغيلية'").fetchone()
    def tearDown(self): self.tmp.cleanup()
    def balanced(self):
        with db.get_connection(self.path) as c:
            rows=c.execute("""SELECT j.journal_id,ROUND(SUM(l.debit),2) d,ROUND(SUM(l.credit),2) cr
                FROM journal_entries j JOIN journal_lines l USING(journal_id) GROUP BY j.journal_id""").fetchall()
            for r in rows:self.assertAlmostEqual(r["d"],r["cr"],places=2)
    def test_revenue_split_and_waffarha_collection(self):
        rid=db.add_revenue({"revenue_date":"2026-11-01","activity_id":self.activity["activity_id"],"description":"تجربة",
            "total_amount":1500,"cash_amount":500,"bank_amount":500,"vodafone_amount":0,"waffarha_amount":500,
            "revenue_account_code":self.activity["revenue_account_code"]},1,self.path)
        db.add_waffarha_collection({"collection_date":"2026-11-02","revenue_id":rid,"amount":300,"bank_account_code":"102"},1,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0],4)
        tb={x["account_code"]:x for x in db.trial_balance(self.path)}
        self.assertEqual(tb["203"]["debit"]-tb["203"]["credit"],150)
        self.assertAlmostEqual(tb["209"]["credit"]-tb["209"]["debit"],166.67,places=2)
        self.assertAlmostEqual(tb["6201"]["debit"],50,places=2)
        self.assertAlmostEqual(tb["405"]["credit"],333.33,places=2)
        self.balanced()
    def test_waffarha_commission_examples_85_and_125(self):
        for amount, commission, net in ((85,8.5,76.5),(125,12.5,112.5)):
            rid=db.add_revenue({"revenue_date":"2026-11-03","activity_id":self.activity["activity_id"],
                "description":"اختبار عمولة وفرها","total_amount":amount,"cash_amount":0,"bank_amount":0,
                "vodafone_amount":0,"waffarha_amount":amount,"revenue_account_code":self.activity["revenue_account_code"]},1,self.path)
            with db.get_connection(self.path) as c:
                row=c.execute("SELECT waffarha_commission_amount,waffarha_receivable_amount FROM revenues WHERE revenue_id=?",(rid,)).fetchone()
            self.assertAlmostEqual(row["waffarha_commission_amount"],commission,places=2)
            self.assertAlmostEqual(row["waffarha_receivable_amount"],net,places=2)
        self.balanced()

    def test_subscription(self):
        db.add_subscription({"sale_date":"2026-11-01","plan_id":38,"customer_name":"عميل","amount":200,"payment_method":"Cash"},1,self.path)
        self.balanced()
    def test_expense(self):
        db.add_expense({"expense_date":"2026-11-01","description":"مصروف اختبار","amount":100,
            "cash_amount":50,"bank_amount":50,"vodafone_amount":0,"other_bank_amount":0,
            "expense_account_code":"6200"},1,self.path)
        self.balanced()
    def test_expense_supplier_discount_posts_gross_cost_and_discount_separately(self):
        eid=db.add_expense({"expense_date":"2026-11-02","description":"فاتورة مورد بخصم",
            "invoice_amount":10000,"discount_amount":1000,"amount":9000,
            "cash_amount":9000,"bank_amount":0,"vodafone_amount":0,"other_bank_amount":0,
            "expense_account_code":"6200"},1,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute("SELECT amount,invoice_amount,discount_amount FROM expenses WHERE expense_id=?",(eid,)).fetchone()
            lines=c.execute("SELECT account_code,debit,credit FROM journal_lines jl JOIN journal_entries je USING(journal_id) WHERE je.transaction_type='EXPENSE' AND je.reference_id=?",(eid,)).fetchall()
        self.assertEqual((row["amount"],row["invoice_amount"],row["discount_amount"]),(9000,10000,1000))
        mapped={r["account_code"]:(r["debit"],r["credit"]) for r in lines}
        self.assertEqual(mapped["6200"],(10000,0))
        self.assertEqual(mapped["411"],(0,1000))
        self.assertEqual(mapped["101"],(0,9000))
        self.balanced()

    def test_captain_wage(self):
        db.add_captain_payment({"payment_date":"2026-11-01","captain_id":self.cap,"wage_type":"KAYAK_DAILY","amount":250},1,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expenses").fetchone()[0],1)
        self.balanced()
    def test_transfer_not_expense(self):
        db.add_manual_journal({"journal_date":"2026-10-31","description":"رصيد افتتاحي",
            "account_1":"101","debit_1":1500,"credit_1":0,
            "account_2":"204","debit_2":0,"credit_2":1500},1,self.path)
        db.add_transfer({"transfer_date":"2026-11-01","from_account_code":"101","to_account_code":"102","amount":1000},1,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expenses").fetchone()[0],0)
        self.balanced()
    def test_refund_limit(self):
        rid=db.add_revenue({"revenue_date":"2026-11-01","activity_id":self.activity["activity_id"],"description":"إيراد",
            "total_amount":100,"cash_amount":100,"bank_amount":0,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":self.activity["revenue_account_code"]},1,self.path)
        db.add_refund({"refund_date":"2026-11-02","source_type":"REVENUE","source_id":rid,"amount":80,"payment_account_code":"101"},1,self.path)
        with self.assertRaises(ValueError):
            db.add_refund({"refund_date":"2026-11-03","source_type":"REVENUE","source_id":rid,"amount":30,"payment_account_code":"101"},1,self.path)
        self.balanced()
    def test_trial_balance_period(self):
        db.add_revenue({"revenue_date":"2026-10-01","activity_id":self.activity["activity_id"],"description":"قديم",
            "total_amount":100,"cash_amount":100,"bank_amount":0,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":self.activity["revenue_account_code"]},1,self.path)
        db.add_revenue({"revenue_date":"2026-11-01","activity_id":self.activity["activity_id"],"description":"جديد",
            "total_amount":200,"cash_amount":200,"bank_amount":0,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":self.activity["revenue_account_code"]},1,self.path)
        rows=db.trial_balance(self.path,date_from="2026-11-01",date_to="2026-11-30")
        cash=next(x for x in rows if x["account_code"]=="101")
        self.assertEqual(cash["debit"],200)
        self.balanced()

    def test_trial_balance_rejects_invalid_date_format(self):
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            db.trial_balance(self.path, date_from="2026/11/01")

    def test_trial_balance_rejects_reversed_date_range(self):
        with self.assertRaisesRegex(ValueError, "البداية"):
            db.trial_balance(self.path, date_from="2026-11-30", date_to="2026-11-01")

    def test_financial_position_from_zero_start(self):
        db.add_revenue({"revenue_date":"2026-06-11","activity_id":self.activity["activity_id"],"description":"إيراد بداية النظام",
            "total_amount":300,"cash_amount":300,"bank_amount":0,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":self.activity["revenue_account_code"]},1,self.path)
        pos=db.financial_position("2026-06-11",self.path)
        self.assertEqual(pos["total_assets"],300)
        self.assertEqual(pos["period_profit"],300)
        self.assertEqual(pos["difference"],0)
        prior=db.financial_position("2024-06-10",self.path)
        self.assertEqual(prior["difference"],0)

    def test_financial_position_deducts_contra_revenue_from_profit(self):
        db.add_manual_journal({"journal_date":"2026-06-11","description":"إيراد تجريبي",
            "account_1":"101","debit_1":1000,"credit_1":0,
            "account_2":"401","debit_2":0,"credit_2":1000},1,self.path)
        db.add_manual_journal({"journal_date":"2026-06-12","description":"مردودات إيراد",
            "account_1":"408","debit_1":100,"credit_1":0,
            "account_2":"101","debit_2":0,"credit_2":100},1,self.path)
        pos=db.financial_position("2026-06-12",self.path)
        self.assertEqual(pos["total_revenue"],1000)
        self.assertEqual(pos["total_contra_revenue"],100)
        self.assertEqual(pos["period_profit"],900)
        self.assertEqual(pos["total_assets"],900)
        self.assertEqual(pos["difference"],0)

    def test_financial_position_ignores_unposted_journal_lines(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO journal_entries(journal_date,transaction_type,description,is_posted) VALUES(?,?,?,?)",
                      ("2026-06-12", "MANUAL", "قيد غير مرحل", 0))
            jid=c.execute("SELECT MAX(journal_id) FROM journal_entries").fetchone()[0]
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(jid,"101",999,0))
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(jid,"401",0,999))
        pos=db.financial_position("2026-06-12",self.path)
        self.assertEqual(pos["total_assets"],0)
        self.assertEqual(pos["period_profit"],0)
        self.assertEqual(pos["difference"],0)

    def test_manual_journal_balanced_and_unbalanced(self):
        jid=db.add_manual_journal({"journal_date":"2026-11-01","description":"قيد افتتاحي",
            "account_1":"101","debit_1":1000,"credit_1":0,
            "account_2":"204","debit_2":0,"credit_2":1000},1,self.path)
        self.assertGreater(jid,0)
        with self.assertRaises(ValueError):
            db.add_manual_journal({"journal_date":"2026-11-01","description":"غير متزن",
                "account_1":"101","debit_1":100,"credit_1":0,
                "account_2":"204","debit_2":0,"credit_2":90},1,self.path)
        self.balanced()

    def test_reservation_and_operation_permit(self):
        customer=db.add_customer({"customer_name":"عميل اختبار","phone":"01000000000"},self.path)
        rid=db.add_reservation({"reservation_date":"2026-11-14","reservation_time":"10:00","customer_id":customer,
            "activity_id":self.activity["activity_id"],"participants":12,"total_amount":1200},1,self.path)
        pid=db.add_operation_permit({"reservation_id":rid,"operation_date":"2026-11-14","participants":12,
            "kayak_count":8,"captain_id":self.cap,"external_boats_count":2,"external_boat_cost":400},1,self.path)
        self.assertGreater(pid,0)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT status FROM reservations WHERE reservation_id=?",(rid,)).fetchone()[0],"OPERATING")
            self.assertEqual(c.execute("SELECT external_boats_count FROM operation_permits WHERE permit_id=?",(pid,)).fetchone()[0],2)

    def test_rowing_session_records_people_time_and_accrues_monthly_rate(self):
        with db.get_connection(self.path) as c:
            boat=c.execute("SELECT boat_id FROM boats WHERE boat_name='Yolette 03'").fetchone()[0]
        sid=db.add_rowing_session({"session_date":"2026-11-14","start_time":"16:00","end_time":"17:30",
            "boat_id":boat,"captain_id":self.cap,"participants":["أحمد","محمد","علي"],"notes":"اختبار"},1,self.path)
        self.assertGreater(sid,0)
        with db.get_connection(self.path) as c:
            row=c.execute("SELECT * FROM rowing_sessions WHERE rowing_session_id=?",(sid,)).fetchone()
            self.assertEqual(row["duration_minutes"],90)
            self.assertEqual(row["captain_rate"],100)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM rowing_session_participants WHERE rowing_session_id=?",(sid,)).fetchone()[0],3)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM journal_entries WHERE transaction_type='ROWING_SESSION_WAGE' AND reference_id=?",(sid,)).fetchone()[0],0)
        report=db.rowing_monthly_report("2026-11-01","2026-11-30",self.path)
        self.assertEqual(report[0]["sessions"],1)
        self.assertEqual(report[0]["participants"],3)
        self.assertEqual(report[0]["accrued_amount"],100)
        self.assertEqual(report[0]["paid_amount"],0)
        self.assertEqual(report[0]["remaining_amount"],100)
        self.assertEqual(report[0]["payment_status"],"متبقي للصرف النقدي")
        # This is an operational month-end payout tracker, not a posted payable/debt.
        self.balanced()

    def test_rowing_monthly_payout_clears_liability_without_double_expense(self):
        with db.get_connection(self.path) as c:
            boat=c.execute("SELECT boat_id FROM boats WHERE boat_name='Yolette 03'").fetchone()[0]
        db.add_rowing_session({"session_date":"2026-11-14","start_time":"16:00","end_time":"17:00",
            "boat_id":boat,"captain_id":self.cap,"participants":["أحمد","محمد","علي"]},1,self.path)
        before_expenses=None
        with db.get_connection(self.path) as c:
            before_expenses=c.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
        db.add_captain_payment({"payment_date":"2026-11-30","captain_id":self.cap,"wage_type":"ROWING_MONTHLY",
            "amount":100,"payment_account_code":"101"},1,self.path)
        with db.get_connection(self.path) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expenses").fetchone()[0],before_expenses+1)
            expense=c.execute("SELECT amount,expense_account_code FROM expenses WHERE expense_account_code='5102'").fetchone()
            self.assertEqual((float(expense['amount']),expense['expense_account_code']),(100.0,'5102'))
            j=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='ROWING_WAGE_SETTLEMENT'").fetchone()[0]
            lines=c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=? ORDER BY account_code",(j,)).fetchall()
            self.assertEqual({r['account_code']:(r['debit'],r['credit']) for r in lines},{'101':(0.0,100.0),'5102':(100.0,0.0)})
        tb={x['account_code']:x for x in db.trial_balance(self.path)}
        self.assertEqual(tb['205']['debit']-tb['205']['credit'],0)
        self.assertEqual(tb['5102']['debit'],100)
        report=db.rowing_monthly_report("2026-11-01","2026-11-30",self.path)[0]
        self.assertEqual(report['paid_amount'],100)
        self.assertEqual(report['remaining_amount'],0)
        with self.assertRaises(ValueError):
            db.add_captain_payment({"payment_date":"2026-11-30","captain_id":self.cap,"wage_type":"ROWING_MONTHLY",
                "amount":1,"payment_account_code":"101"},1,self.path)
        self.balanced()

    def test_kayak_daily_wage_is_same_day_cash_only_and_clears_accrual(self):
        with self.assertRaisesRegex(ValueError, "نقدًا من الصندوق"):
            db.add_captain_payment({"payment_date":"2026-11-14","captain_id":self.cap,"wage_type":"KAYAK_DAILY",
                "amount":75,"payment_account_code":"104"},1,self.path)
        rid=db.add_revenue({"revenue_date":"2026-11-14","activity_id":self.activity["activity_id"],
            "description":"تشغيل كاياك اختبار","total_amount":300,"cash_amount":300,"bank_amount":0,
            "vodafone_amount":0,"waffarha_amount":0,"revenue_account_code":self.activity["revenue_account_code"]},1,self.path)
        db.record_kayak_captain_rates(rid,"Yacht Drive",2,[self.cap],1,self.path,rate_value=75)
        pid=db.add_captain_payment({"payment_date":"2026-11-14","captain_id":self.cap,"wage_type":"KAYAK_DAILY",
            "amount":75,"payment_account_code":"101"},1,self.path)
        with db.get_connection(self.path) as c:
            row=c.execute("SELECT payment_account_code FROM captain_payments WHERE payment_id=?",(pid,)).fetchone()
            self.assertEqual(row['payment_account_code'],'101')
            self.assertEqual(c.execute("SELECT COUNT(*) FROM expenses").fetchone()[0],0)
            journal=c.execute("SELECT journal_id FROM journal_entries WHERE transaction_type='KAYAK_WAGE_SETTLEMENT' AND reference_id=?",(pid,)).fetchone()[0]
            lines={r['account_code']:(r['debit'],r['credit']) for r in c.execute("SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?",(journal,))}
            self.assertEqual(lines,{'5101':(75.0,0.0),'101':(0.0,75.0)})
        self.assertTrue(db.assert_day_close_ready("2026-11-14",self.path))
        self.balanced()

    def test_rowing_session_enforces_boat_capacity_and_four_people_limit(self):
        with db.get_connection(self.path) as c:
            skiff=c.execute("SELECT boat_id FROM boats WHERE boat_name='Skiff 01'").fetchone()[0]
        payload={"session_date":"2026-11-14","start_time":"10:00","end_time":"11:00",
            "boat_id":skiff,"captain_id":self.cap,"participants":["أ","ب"]}
        with self.assertRaises(ValueError): db.add_rowing_session(payload,1,self.path)
        payload["participants"]=["أ","ب","ج","د","هـ"]
        with self.assertRaises(ValueError): db.add_rowing_session(payload,1,self.path)

    def test_boat_capacity_validation(self):
        boat=db.add_boat({"boat_code":"K-01","boat_name":"كاياك اختبار","participant_capacity":2},self.path)
        self.assertGreater(boat,0)
        with self.assertRaises(ValueError):
            db.add_boat({"boat_name":"سعة غير صحيحة","participant_capacity":0},self.path)


    def test_posted_period_control_flags_unposted_and_checks_balance(self):
        db.add_revenue({"revenue_date":"2026-11-05","activity_id":self.activity["activity_id"],"description":"إيراد مرحل",
            "total_amount":120,"cash_amount":120,"bank_amount":0,"vodafone_amount":0,"waffarha_amount":0,
            "revenue_account_code":self.activity["revenue_account_code"]},1,self.path)
        with db.get_connection(self.path) as c:
            cur=c.execute("INSERT INTO journal_entries(journal_date,transaction_type,description,is_posted) VALUES(?,?,?,0)",
                          ("2026-11-06","TEST","قيد غير مرحل"))
            jid=cur.lastrowid
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(jid,"101",50,0))
            c.execute("INSERT INTO journal_lines(journal_id,account_code,debit,credit) VALUES(?,?,?,?)",(jid,"402",0,50))
        result=db.posted_period_control("2026-11-01","2026-11-30",self.path)
        self.assertEqual(result["posted_entries"],1)
        self.assertEqual(result["unposted_entries"],1)
        self.assertEqual(result["unbalanced_posted_entries"],0)
        self.assertAlmostEqual(result["difference"],0,places=2)
        self.assertAlmostEqual(result["net_revenue"],120,places=2)

if __name__=="__main__":unittest.main()
