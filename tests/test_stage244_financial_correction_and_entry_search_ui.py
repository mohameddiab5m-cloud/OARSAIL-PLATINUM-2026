from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class Stage244UiTests(unittest.TestCase):
    def test_revenue_register_exposes_date_and_captain_rate_editing(self):
        app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
        start=app.index('        elif kind=="revenues":')
        end=app.index('        elif kind=="subscriptions":',start)
        block=app[start:end]
        self.assertIn('تعديل تاريخ الإيراد المحدد',block)
        self.assertIn('تعديل ريت الكباتن للعملية المحددة',block)
        self.assertIn('def edit_selected_kayak_captain_rates(self):',app)
        self.assertIn('هل تريد تصحيح القيد المحاسبي؟',app)
    def test_captain_editor_supports_typed_name_filter(self):
        app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
        start=app.index('    def edit_selected_kayak_captain_rates(')
        end=app.index('    def show_kayak_captain_rates(',start)
        block=app[start:end]
        self.assertIn('state="normal"',block)
        self.assertIn('attach_captain_name_picker(captain_box,captain_names)',block)
        self.assertIn('SELECT captain_id,captain_name FROM captains WHERE is_active=1',block)
    def test_captain_rate_dialogs_use_valid_tk_grid_padding_options(self):
        app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
        start=app.index('    def edit_selected_kayak_captain_rates(self):')
        end=app.index('    def show_kayak_captain_rates(self):',start)
        block=app[start:end]
        self.assertNotRegex(block,r"\bpad\s*=")
        self.assertIn("padx=6,pady=8",block)
        report_start=app.index('    def show_kayak_captain_rates(self):')
        report_block=app[report_start:]
        self.assertNotRegex(report_block,r"\bpad\s*=")
        self.assertIn("padx=6,pady=3",report_block)
        self.assertIn('def move_full_rate_day():',report_block)
        self.assertIn('def save_move():',report_block)
    def test_expense_form_is_wider_and_searchable(self):
        app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
        start=app.index('    def add_expense(self):')
        end=app.index('    def add_boat_rental_expense(self, parent=None, on_saved=None):',start)
        block=app[start:end]
        self.assertIn('width=1000',block)
        self.assertIn('combo_editable',block)
        self.assertIn('bind_search(main_widget',block)
        self.assertIn('bind_search(sub_widget',block)
    def test_release_version_and_stage_are_current(self):
        import re
        version=(ROOT/"VERSION.txt").read_text().strip()
        build=(ROOT/"build_windows.bat").read_text(encoding="utf-8")
        stage_match=re.search(r"echo Version %APP_VERSION% - Stage (\d+)",build)
        self.assertIsNotNone(stage_match)
        stage=stage_match.group(1)
        self.assertIn(f"Stage{stage} / {version}",(ROOT/"BUILD_WINDOWS_11_AR.txt").read_text(encoding="utf-8"))
if __name__=="__main__": unittest.main()
