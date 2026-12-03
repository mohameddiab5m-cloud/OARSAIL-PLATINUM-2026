import unittest
from pathlib import Path
APP=Path(__file__).resolve().parents[1]/'src'/'app.py'
class Stage113ReportPreviewLayoutTests(unittest.TestCase):
    def test_report_actions_have_dedicated_grid_not_shared_filter_bar(self):
        s=APP.read_text(encoding='utf-8')
        self.assertIn('actions=ttk.LabelFrame(parent,text="أوامر التقرير المحدد"',s)
        self.assertIn('btn.grid(row=idx//5,column=idx%5,sticky="ew"',s)
        self.assertIn('عرض / تحديث التقرير',s)
    def test_report_actions_are_reordered_above_expanding_report_grid(self):
        s=APP.read_text(encoding='utf-8')
        self.assertIn('actions.pack_configure(before=report_wrap)',s)
        self.assertIn('("فتح التقرير للمراجعة",open_selected_report_preview)',s)
        self.assertIn('("طباعة التقرير / PDF",print_selected_report)',s)
        self.assertIn('def open_selected_report_preview():',s)
        self.assertIn('def print_selected_report():',s)

    def test_report_actions_use_compact_five_column_grid_with_visible_captions(self):
        s=APP.read_text(encoding='utf-8')
        self.assertIn('btn.grid(row=idx//5,column=idx%5,sticky="ew"',s)
        self.assertIn('width=20',s)
        self.assertIn('ipady=1',s)
        self.assertIn('text="فتح تقرير وفرها"',s)
        self.assertIn('("تصدير ميزان المراجعة CSV",export_selected_range)',s)
        self.assertNotIn('row=1,column=3,sticky="ew"',s)

    def test_full_preview_wraps_long_text_and_has_zoom_controls(self):
        s=APP.read_text(encoding='utf-8')
        self.assertIn('overflow-wrap:anywhere',s)
        self.assertIn('تكبير التقرير',s)
        self.assertIn('تصغير التقرير',s)
        self.assertIn('معاينة كاملة قبل الطباعة',s)
    def test_print_preview_has_repeating_table_header_and_a4_landscape(self):
        s=APP.read_text(encoding='utf-8')
        self.assertIn('display:table-header-group',s)
        self.assertIn('@page{size:A4 landscape',s)
if __name__=='__main__': unittest.main()
