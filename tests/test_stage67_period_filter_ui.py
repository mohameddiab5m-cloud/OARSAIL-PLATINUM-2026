import unittest
from pathlib import Path

class Stage67PeriodFilterUITests(unittest.TestCase):
    def test_all_date_based_list_tables_have_period_filter_controls(self):
        source=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('date_keys=[x[0] for x in columns if x[0]=="date" or x[0].endswith("_date")]',source)
        self.assertIn('text="من تاريخ"',source)
        self.assertIn('text="إلى تاريخ"',source)
        self.assertIn('text="عرض الفترة"',source)

if __name__=='__main__': unittest.main()
