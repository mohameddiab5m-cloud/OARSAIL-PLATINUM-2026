from pathlib import Path
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
sys.path.insert(0, str(ROOT / "src"))
import database as db


class Stage172ApprovedRevenueSourcePanelTests(unittest.TestCase):
    def test_source_tiles_include_all_nine_supported_revenue_sources(self):
        block = APP[APP.index("source_buttons = ["):APP.index("source_grid =", APP.index("source_buttons = ["))]
        for label, code in (
            ("الكاياك", "KAYAKING"), ("التجديف", "ROWING"),
            ("الأرجوميتر", "ERGOMETER"), ("SUP", "SUP"),
            ("اليوجا", "YOGA"), ("تأجير المراكب", "BOAT_RENTAL"),
            ("إيجار الجيم", "GYM_RENT"), ("إيرادات أخرى", "OTHER")
        ):
            self.assertIn(f'("{label}","{code}"', block)
        self.assertEqual(block.count('("'), 9)
        self.assertIn('("اللانش","LANCH"', block)

    def test_each_tile_resolves_to_an_activity_and_its_revenue_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stage172.sqlite"
            db.initialize(path)
            with db.get_connection(path) as con:
                rows = con.execute(
                    "SELECT activity_name,revenue_account_code FROM activities "
                    "WHERE is_active=1 AND revenue_account_code IS NOT NULL"
                ).fetchall()
                names = {str(r["activity_name"]).strip(): str(r["revenue_account_code"]).strip() for r in rows}
                self.assertIn("KAYAKING", names)
                self.assertIn("ROWING", names)
                self.assertIn("ERGOMETER", names)
                self.assertIn("SUP", names)
                self.assertTrue(any("يوجا" in name for name in names))
                self.assertTrue(any("مراكب" in name for name in names))
                self.assertIn("إيجار الجيم", names)
                self.assertIn("إيرادات أخرى", names)
                for account_code in names.values():
                    self.assertIsNotNone(con.execute(
                        "SELECT 1 FROM accounts WHERE account_code=?", (account_code,)
                    ).fetchone())


if __name__ == "__main__":
    unittest.main()
