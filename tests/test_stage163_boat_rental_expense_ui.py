import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
class Stage163BoatRentalExpenseUITests(unittest.TestCase):
    def test_expense_register_exposes_separate_boat_rental_action(self):
        self.assertIn('("تأجير مراكب من الغير",self.add_boat_rental_expense)',APP)
        self.assertIn('def add_boat_rental_expense(self):',APP)
    def test_form_has_lessor_boat_time_and_safety_equipment_fields(self):
        for label in ('اسم المؤجر','رقم موبايل المؤجر','نوع المركب','عدد المراكب','سعر الساعة للمركب',
                      'عدد الساعات المؤجرة','وقت الاستلام','وقت الإرجاع','عدد المجاديف المستلمة',
                      'عدد اللايف جاكيت المستلمة','إجمالي تكلفة التأجير'):
            self.assertIn(label,APP)
if __name__=='__main__': unittest.main()
