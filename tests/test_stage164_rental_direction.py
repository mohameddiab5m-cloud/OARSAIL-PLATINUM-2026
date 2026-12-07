import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
DB=(ROOT/"src"/"database.py").read_text(encoding="utf-8")
class Stage165RentalDirectionTests(unittest.TestCase):
    def test_revenue_form_is_for_academy_boats_rented_to_customer(self):
        self.assertIn("بيانات مركب الأكاديمية المؤجر للعميل",APP)
        self.assertNotIn('("اسم المؤجر","lessor_name",None)',APP)
        self.assertNotIn('("رقم موبايل المؤجر","lessor_phone",None)',APP)
        self.assertIn('"lessor_name":"","lessor_phone":""',APP)
    def test_lessor_is_required_only_for_rental_expense(self):
        self.assertIn('boat_type=boat_type or "أخرى"',DB)
        self.assertIn('lessor=lessor or "مؤجر غير محدد"',DB)
        self.assertIn("تأجير مراكب من الغير",APP)
        self.assertIn("مصروف مستقل على حساب 5116",APP)
if __name__=="__main__": unittest.main()
