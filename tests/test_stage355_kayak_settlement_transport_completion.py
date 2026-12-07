import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as security


class Stage355SettlementTransportCompletionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'stage355.sqlite'
        db.initialize(self.path)
        with db.get_connection(self.path) as conn:
            security.create_first_admin(conn, 'stage355_admin', 'مدير الاختبار', 'Stage355Pass#2026Strong')
            self.user_id = conn.execute("SELECT user_id FROM users WHERE username='stage355_admin'").fetchone()[0]
            self.activity_id = conn.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' LIMIT 1").fetchone()[0]

    def tearDown(self):
        self.tmp.cleanup()

    def test_transport_account_is_separate_from_existing_payroll_account(self):
        with db.get_connection(self.path) as conn:
            conn.execute("INSERT OR IGNORE INTO accounts(account_code,account_name,account_type) VALUES('5105','رواتب الموظفين والإداريين','EXPENSE')")
            payroll = conn.execute("SELECT account_name FROM accounts WHERE account_code='5105'").fetchone()
            transport = conn.execute("SELECT account_name FROM accounts WHERE account_code='5107'").fetchone()
        self.assertIn('رواتب', payroll['account_name'])
        self.assertEqual(transport['account_name'], 'بدل انتقالات ومواصلات')

    def test_transport_allowance_categories_post_to_one_dedicated_account(self):
        for kind in ('بدل مواصلات', 'بدلات انتقال الموظفين', 'بدلات انتقال الكباتن', 'بدلات انتقال عمال الصيانة', 'انتقالات عمل'):
            result = db.add_transport_allowance({
                'allowance_type': kind, 'beneficiary_name': 'أحمد عتيق',
                'allowance_date': '2026-11-20', 'reason': 'انتقال لمهمة عمل',
                'amount': 100, 'payment_account_code': '101', 'activity_id': self.activity_id,
            }, self.user_id, self.path)
            with db.get_connection(self.path) as conn:
                expense = conn.execute('SELECT expense_account_code FROM expenses WHERE expense_id=?', (result['expense_id'],)).fetchone()
                lines = conn.execute('SELECT account_code,debit,credit FROM journal_lines WHERE journal_id=?', (result['journal_id'],)).fetchall()
            self.assertEqual(expense['expense_account_code'], '5107')
            self.assertEqual({r['account_code'] for r in lines}, {'5107', '101'})
            self.assertAlmostEqual(sum(float(r['debit']) for r in lines), 100)
            self.assertAlmostEqual(sum(float(r['credit']) for r in lines), 100)

    def test_transport_summary_groups_by_beneficiary_without_double_counting(self):
        for amount, name in ((100, 'أحمد عتيق'), (150, 'أحمد عتيق'), (75, 'حمزة أحمد')):
            db.add_transport_allowance({
                'allowance_type': 'بدل مواصلات', 'beneficiary_name': name,
                'allowance_date': '2026-11-20', 'reason': 'اختبار', 'amount': amount,
                'payment_account_code': '101',
            }, self.user_id, self.path)
        report = db.transport_allowance_summary('2026-11-01', '2026-11-30', self.path)
        self.assertEqual(report['account_code'], '5107')
        self.assertEqual(report['total_amount'], 325)
        self.assertEqual(report['transaction_count'], 3)
        ahmed = next(x for x in report['beneficiaries'] if x['beneficiary_name'] == 'أحمد عتيق')
        self.assertEqual(ahmed['total_amount'], 250)
        self.assertEqual(ahmed['transaction_count'], 2)

    def test_legacy_expense_candidate_search_is_read_only(self):
        with db.get_connection(self.path) as conn:
            conn.execute("INSERT INTO expenses(expense_date,description,amount,cash_amount,expense_account_code) VALUES(?,?,?,?,?)",
                         ('2026-11-20', 'بدل انتقال أحمد عتيق', 100, 100, '6200'))
            expense_id = conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        candidates = db.transport_legacy_candidates('أحمد عتيق', 100, path=self.path)
        self.assertEqual([x['expense_id'] for x in candidates], [expense_id])
        with db.get_connection(self.path) as conn:
            row = conn.execute('SELECT expense_account_code,amount FROM expenses WHERE expense_id=?', (expense_id,)).fetchone()
        self.assertEqual(row['expense_account_code'], '6200')
        self.assertEqual(row['amount'], 100)

    def test_owner_settlement_formula_uses_actual_fleet_boat_days(self):
        with db.get_connection(self.path) as conn:
            owner = conn.execute("SELECT owner_id FROM kayak_owners WHERE owner_type='EXTERNAL' AND owner_name LIKE '%بوردز%' LIMIT 1").fetchone()[0]
            boats = conn.execute('SELECT kayak_boat_id,owner_id FROM kayak_fleet_boats').fetchall()
            for boat in boats:
                for day in range(1, 11):
                    conn.execute('INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?,?)',
                                 (boat['kayak_boat_id'], f'2026-11-{day:02d}'))
            conn.execute("INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-10',?,'إيراد',100000,100000,'402')", (self.activity_id,))
            conn.execute("INSERT INTO expenses(expense_date,activity_id,description,amount,cash_amount,expense_account_code) VALUES('2026-11-11',?,'أجور كاياك',20000,20000,'5101')", (self.activity_id,))
        result = db.create_kayak_owner_settlement(owner, '2026-11-01', '2026-11-30', 17, self.user_id, self.path)
        self.assertEqual(result['total_operating_boat_days'], 30)
        self.assertEqual(result['owner_operating_boat_days'], 17)
        self.assertEqual(result['net_revenue'], 80000)
        self.assertEqual(result['due_amount'], 7706.67)

    def test_owner_days_cannot_exceed_fleet_days(self):
        with db.get_connection(self.path) as conn:
            owner = conn.execute("SELECT owner_id FROM kayak_owners WHERE owner_type='EXTERNAL' AND owner_name LIKE '%بوردز%' LIMIT 1").fetchone()[0]
            boats = conn.execute('SELECT kayak_boat_id FROM kayak_fleet_boats').fetchall()
            for boat in boats:
                conn.execute('INSERT INTO kayak_boat_operations(kayak_boat_id,operation_date) VALUES(?,?)',
                             (boat['kayak_boat_id'], '2026-11-10'))
            conn.execute("INSERT INTO revenues(revenue_date,activity_id,description,total_amount,cash_amount,revenue_account_code) VALUES('2026-11-10',?,'إيراد',100000,100000,'402')", (self.activity_id,))
        with self.assertRaisesRegex(ValueError, 'عدد مراكب المستفيد المستخدمة فعليًا'):
            db.create_kayak_owner_settlement(owner, '2026-11-01', '2026-11-30', 17, self.user_id, self.path,
                                             total_boat_count=30, owner_boat_count=16, operating_days=1)

    def test_ui_preview_uses_fleet_boat_days_in_same_formula_as_database(self):
        source = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('day_rate = float(summary_data["net_revenue"]) / total_boat_days', source)
        self.assertIn('أيام وجود إيراد كاياك', source)
        self.assertIn('5107', source)


if __name__ == '__main__':
    unittest.main()
