from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
DB=(ROOT/'src'/'database.py').read_text(encoding='utf-8')
class Stage232RowingAttendanceUITests(unittest.TestCase):
    def test_attendance_form_contains_required_boat_and_two_captain_fields(self):
        self.assertIn('متابعة حضور حصص التجديف',APP)
        self.assertIn('نوع المركب *',APP)
        self.assertIn('الكابتن المسؤول *',APP)
        self.assertIn('الكابتن المرافق',APP)
    def test_attendance_grid_tracks_subscription_and_present_absent(self):
        self.assertIn('الاشتراك / الجلسات المتبقية',APP)
        self.assertIn('values=["حاضر","غائب"]',APP)
        self.assertIn('attendance_status',APP)
    def test_approved_rates_are_90_and_100(self):
        self.assertIn('1–2 فرد: 90 جنيه  |  3–4 أفراد: 100 جنيه',APP)
        self.assertIn('rate=90 if present_count<=2 else 100',DB)
    def test_absent_trainee_does_not_consume_subscription(self):
        self.assertIn('if sale_id and status=="PRESENT":',DB)
    def test_companion_captain_is_persisted_without_assumed_separate_pay(self):
        self.assertIn('assistant_captain_id INTEGER REFERENCES captains(captain_id)',DB)
        self.assertIn('assistant_captain_id',APP)
if __name__=='__main__': unittest.main()
