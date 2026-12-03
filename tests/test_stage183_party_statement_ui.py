from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')

class Stage183PartyStatementUITests(unittest.TestCase):
    def test_accounts_workspace_exposes_party_statement(self):
        self.assertIn('"كشف حساب عميل / طرف",self.show_party_account_statement', APP)
    def test_statement_has_date_filter_excel_and_pdf_actions(self):
        start=APP.index('    def show_party_account_statement(self):')
        end=APP.index('    def show_party_balances_report(', start)
        body=APP[start:end]
        self.assertIn('db.account_statement_report', body)
        self.assertIn('parse_user_date', body)
        self.assertIn('تصدير Excel', body)
        self.assertIn('طباعة / PDF', body)
        self.assertIn('closing_side_actual', body)

if __name__=='__main__': unittest.main()
