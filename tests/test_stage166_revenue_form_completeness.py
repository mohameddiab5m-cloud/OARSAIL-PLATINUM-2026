from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")

class Stage166RevenueFormCompletenessTests(unittest.TestCase):
    def test_movement_reference_is_visible_and_activity_specific(self):
        self.assertIn('movement_ref = tk.StringVar', APP)
        for code in ("KAYAKING", "ROWING", "ERGOMETER", "SUP", "YOGA", "LANCH", "BOAT_RENTAL", "GYM_RENT", "OTHER"):
            self.assertIn(f'"{code}"', APP)

    def test_customer_type_covers_individual_group_and_platform_channels(self):
        for value in ("عميل فردي", "مجموعة", "رحلة", "وفرها", "طلبات", "Tribs", "جهة مؤسسية"):
            self.assertIn(value, APP)

    def test_customer_phone_can_be_filled_from_existing_customer(self):
        self.assertIn('customer_widget.bind("<FocusOut>", customer_typed, add="+")', APP)

if __name__ == "__main__":
    unittest.main()
