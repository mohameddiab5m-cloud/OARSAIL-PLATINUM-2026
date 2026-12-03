from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]

class Stage98RevenueItemManagerTests(unittest.TestCase):
    def test_schema_has_independent_revenue_catalog(self):
        source=(ROOT/'src'/'database.py').read_text(encoding='utf-8')
        self.assertIn('CREATE TABLE IF NOT EXISTS revenue_items',source)
        self.assertIn('revenue_account_code TEXT NOT NULL REFERENCES accounts(account_code)',source)
        self.assertIn('is_active INTEGER NOT NULL DEFAULT 1',source)

    def test_catalog_crud_and_audit_helpers_exist(self):
        source=(ROOT/'src'/'database.py').read_text(encoding='utf-8')
        self.assertIn('def add_revenue_item(',source)
        self.assertIn('def set_revenue_item_active(',source)
        self.assertIn('Revenue catalog status changed',source)

    def test_manager_is_available_and_revenue_form_uses_catalog(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('("مدير بنود الإيرادات",self.manage_revenue_items)',source)
        self.assertIn('def manage_revenue_items(self):',source)
        self.assertIn('("revenue_item","بند الإيراد (اختياري)"',source)
        self.assertIn('selected_item["revenue_account_code"]',source)

if __name__=='__main__': unittest.main()
