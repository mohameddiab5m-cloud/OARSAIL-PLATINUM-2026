import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
class Stage163BoatRentalExpenseUITests(unittest.TestCase):
    def test_expense_register_exposes_separate_boat_rental_action(self):
        self.assertIn('("تأجير مراكب من الغير",self.add_boat_rental_expense)',APP)
        self.assertIn('def add_boat_rental_expense(self, parent=None, on_saved=None):',APP)
    def test_form_has_lessor_boat_time_and_safety_equipment_fields(self):
        for label in ('اسم المؤجر','رقم موبايل المؤجر','نوع المركب','عدد المراكب','سعر الساعة للمركب',
                      'عدد الساعات المؤجرة','وقت الاستلام','وقت الإرجاع','عدد المجاديف المستلمة',
                      'عدد اللايف جاكيت المستلمة','إجمالي تكلفة التأجير'):
            self.assertIn(label,APP)
    def test_standard_lists_have_explicit_search_button_and_enter(self):
        self.assertIn('text="بحث",command=lambda:render()', APP)
        self.assertIn('search.bind("<Return>"', APP)

    def test_all_standard_forms_block_duplicate_save_clicks(self):
        self.assertIn('self._save_in_progress = False', APP)
        self.assertIn('if self._save_in_progress or not self.winfo_exists():', APP)

    def test_advance_form_includes_captain_picker(self):
        self.assertIn('(\"captain\",\"الكابتن (اختياري)\",\"combo\"', APP)

if __name__=='__main__': unittest.main()
