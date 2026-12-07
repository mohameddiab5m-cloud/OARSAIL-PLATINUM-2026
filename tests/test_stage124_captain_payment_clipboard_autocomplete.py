from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "app.py"


class Stage124CaptainPaymentClipboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP.read_text(encoding="utf-8")
        cls.payment_block = cls.source[
            cls.source.index("    def add_captain_payment(self):"):
            cls.source.index("    def add_transfer(self):")
        ]
        cls.dialog_block = cls.source[
            cls.source.index("class FormDialog("):
            cls.source.index("class AcademyWindow(")
        ]

    def test_six_captain_fields_support_clipboard_paste_and_autocomplete(self):
        self.assertIn("for idx in range(6):", self.payment_block)
        self.assertIn('self.attach_captain_name_picker(cb,captain_names)', self.payment_block)
        self.assertIn('widget.bind("<KeyRelease>",filter_names,add="+")', self.source)
        self.assertIn('widget.bind("<<Paste>>",lambda _e:widget.after_idle(filter_names),add="+")', self.source)
        self.assertIn('state="normal",justify="right"', self.payment_block)

    def test_captain_name_is_resolved_to_registered_id_before_save(self):
        self.assertIn("cmap={r[\"captain_name\"]:int(r[\"captain_id\"]) for r in caps}", self.payment_block)
        self.assertIn("captain_id=cmap.get(name)", self.payment_block)
        self.assertIn("if captain_id is None:", self.payment_block)
        self.assertIn('"captain_id":captain_id', self.payment_block)

    def test_wage_type_and_cash_account_are_validated(self):
        self.assertIn('wage_type_labels={"أجر تجديف شهري":"ROWING_MONTHLY"}', self.payment_block)
        self.assertIn('if wage_type != "ROWING_MONTHLY"', self.payment_block)
        self.assertIn('أجور الكاياك تُصرف تلقائيًا مع كل عملية تشغيل', self.payment_block)
        self.assertIn("cash=c.execute(\"SELECT account_code,account_name FROM accounts WHERE account_code='101' AND is_active=1\")", self.payment_block)
        self.assertIn('if account_var.get()!=f"نقدي فقط – {cash_label}":', self.payment_block)
        self.assertIn('"payment_account_code":"101"', self.payment_block)

    def test_form_dialog_supports_editable_combo_and_multiline_notes(self):
        self.assertIn('elif kind=="combo_editable":', self.dialog_block)
        self.assertIn('state="normal"', self.dialog_block)
        self.assertIn('elif kind=="memo":', self.dialog_block)
        self.assertIn('elif kind=="readonly":', self.dialog_block)
        self.assertIn('w.configure(state="readonly")', self.dialog_block)
        self.assertIn('w.get("1.0","end").strip() if kind=="memo"', self.dialog_block)


if __name__ == "__main__":
    unittest.main()
