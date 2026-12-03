import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from app import parse_user_date, display_user_date, validate_form_dates

class GlobalDateHandlingTests(unittest.TestCase):
    def test_all_supported_formats_parse_to_same_date(self):
        expected="2026-06-13"
        for value in ("13-06-2026", "13/06/2026", "2026-06-13"):
            self.assertEqual(parse_user_date(value).isoformat(), expected)

    def test_form_date_fields_are_normalized(self):
        values={"date":"13-06-2026", "payment_date":"14/06/2026", "date_from":"2026-06-01", "date_to":"30-06-2026"}
        fields=[("date","التاريخ","text",None,""),("payment_date","تاريخ الصرف","text",None,""),
                ("date_from","من تاريخ","text",None,""),("date_to","إلى تاريخ","text",None,"")]
        validate_form_dates(values,fields)
        self.assertEqual(values,{"date":"2026-06-13","payment_date":"2026-06-14","date_from":"2026-06-01","date_to":"2026-06-30"})

    def test_display_uses_day_month_year(self):
        self.assertEqual(display_user_date("2026-06-13"),"13-06-2026")

    def test_invalid_calendar_date_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"13-06-2026"):
            parse_user_date("31-11-2026")

    def test_reversed_date_range_is_rejected(self):
        values={"date_from":"20-06-2026","date_to":"13-06-2026"}
        fields=[("date_from","من تاريخ","text",None,""),("date_to","إلى تاريخ","text",None,"")]
        with self.assertRaisesRegex(ValueError,"البداية"):
            validate_form_dates(values,fields)

if __name__=="__main__": unittest.main()
