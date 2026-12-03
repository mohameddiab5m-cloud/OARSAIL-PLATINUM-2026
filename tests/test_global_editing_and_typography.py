from pathlib import Path
import unittest

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"

class GlobalEditingAndTypographyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP.read_text(encoding="utf-8")

    def test_clipboard_shortcuts_cover_cut_and_paste_in_text_forms(self):
        self.assertIn('self.bind_all("<Control-x>"', self.source)
        self.assertIn('self.bind_all("<Control-X>"', self.source)
        self.assertIn('self.bind_all("<Control-v>"', self.source)
        self.assertIn('self.bind_all("<Control-V>"', self.source)
        self.assertIn('self._shortcut_action("Cut")', self.source)
        self.assertIn('self._shortcut_action("Paste")', self.source)
        self.assertIn('widget.event_generate(f"<<{action}>>")', self.source)

    def test_data_entry_fields_are_explicitly_editable_and_focusable(self):
        self.assertIn('ttk.Entry(row,width=field_width,justify="right",state="normal",takefocus=True,font=("Segoe UI",10))', self.source)
        self.assertIn('ttk.Combobox(row,values=opts,state="readonly",width=38,justify="right",takefocus=True)', self.source)
        self.assertIn('takefocus=True,state="normal"', self.source)
        self.assertIn('label="لصق"', self.source)

    def test_right_click_edit_menu_has_standard_actions(self):
        for action in ('label="قص"', 'label="نسخ"', 'label="لصق"', 'label="تحديد الكل"'):
            self.assertIn(action, self.source)

    def test_default_ttk_labels_are_bold(self):
        self.assertIn('self.style.configure("TLabel",font=("Segoe UI",12,"bold"),background="#DDF3FA",foreground="#000000")', self.source)
        self.assertIn('self.style.configure("TLabel",font=("Segoe UI",12,"bold"),background="#DDF3FA",foreground="#000000")', self.source)

if __name__ == "__main__":
    unittest.main()
