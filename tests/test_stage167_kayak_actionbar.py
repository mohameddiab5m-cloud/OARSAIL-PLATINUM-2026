from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
class Stage167KayakActionbarTests(unittest.TestCase):
    def test_entry_has_save_print_cancel_customers_and_booking_actions(self):
        for label in ("حفظ الإيراد","حفظ وطباعة","إلغاء","العملاء","عرض الحجوزات","جديد","فتح ريت الكباتن"):
            self.assertIn(f'text="{label}"',APP)
    def test_manual_customer_toggle_is_visible_and_controls_editability(self):
        self.assertIn('text="عميل جديد (إدخال يدوي)"',APP)
        self.assertIn('customer_input.configure(state=("normal" if manual_customer_var.get() else "readonly"))',APP)
    def test_save_and_print_uses_current_recent_register(self):
        self.assertIn('def save_and_print():',APP)
        self.assertIn('self.print_treeview(tree_widget,"إيصال تسجيل الإيراد")',APP)
    def test_payment_grid_uses_zero_gutters_for_single_line_borders(self):
        self.assertIn('sticky="nsew",padx=0,pady=0)',APP)
if __name__=="__main__": unittest.main()
