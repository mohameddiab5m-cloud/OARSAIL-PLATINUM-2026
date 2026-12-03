from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class CaptainRateOldNewEditorTests(unittest.TestCase):
    def test_editor_shows_old_and_new_values_side_by_side(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        start=app.index('    def edit_selected_kayak_captain_rates(')
        end=app.index('    def show_kayak_captain_rates(',start)
        block=app[start:end]
        self.assertIn('البيانات القديمة المسجلة',block)
        self.assertIn('البيانات الجديدة بعد التعديل',block)
        for label in ('اسم الكابتن','قيمة الريت بالجنيه','تاريخ الريت','نوع التكليف'):
            self.assertIn(label,block)
        self.assertIn('def load_assignment(',block)
        self.assertIn('new_captain.set(a["captain_name"])',block)
        self.assertIn('new_rate.set(f"{float(a[\'rate\']):.2f}")',block)
        self.assertIn('new_date.set(display_user_date(effective_date))',block)
    def test_editor_calls_supported_database_api(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        start=app.index('    def edit_selected_kayak_captain_rates(')
        end=app.index('    def show_kayak_captain_rates(',start)
        block=app[start:end]
        self.assertIn('correct_journal=True)',block)
        self.assertNotIn('new_assignment_role=',block)
    def test_old_values_are_read_only_and_new_values_are_editable(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        start=app.index('    def edit_selected_kayak_captain_rates(')
        end=app.index('    def show_kayak_captain_rates(',start)
        block=app[start:end]
        self.assertIn('state="readonly"',block)
        self.assertIn('ttk.Entry(parent,textvariable=var,width=30,justify="center")',block)
if __name__=='__main__': unittest.main()
