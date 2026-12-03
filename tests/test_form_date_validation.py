import sys
import unittest
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from app import validate_form_dates

class FormDateValidationTests(unittest.TestCase):
    def test_accepts_valid_iso_date(self):
        validate_form_dates({"date":"2026-11-14"},[("date","تاريخ العملية","text",None,"")])

    def test_accepts_display_date_and_normalizes_to_iso(self):
        values={"date":"13-06-2026"}
        validate_form_dates(values,[("date","تاريخ الإيراد","text",None,"")])
        self.assertEqual(values["date"],"2026-06-13")

    def test_accepts_slash_date_and_normalizes_to_iso(self):
        values={"date":"13/06/2026"}
        validate_form_dates(values,[("date","تاريخ الإيراد","text",None,"")])
        self.assertEqual(values["date"],"2026-06-13")

    def test_rejects_invalid_date_before_write(self):
        with self.assertRaisesRegex(ValueError,"13-06-2026"):
            validate_form_dates({"date":"31/11/2026"},[("date","تاريخ العملية","text",None,"")])

    def test_allows_optional_blank_date(self):
        validate_form_dates({"acquisition_date":""},[("acquisition_date","تاريخ الاقتناء","text",None,"")])

    def test_rejects_reversed_range(self):
        with self.assertRaisesRegex(ValueError,"البداية"):
            validate_form_dates({"date_from":"2026-12-01","date_to":"2026-11-30"},
                [("date_from","من تاريخ","text",None,""),("date_to","إلى تاريخ","text",None,"")])

if __name__=="__main__": unittest.main()
