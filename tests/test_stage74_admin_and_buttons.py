import unittest
from pathlib import Path
APP=(Path(__file__).resolve().parents[1]/'src'/'app.py').read_text(encoding='utf-8')
class Stage74AdminAndButtonsTests(unittest.TestCase):
    def test_customer_edit_is_registered_in_write_route_map(self):
        self.assertIn('"edit_selected_customer":"customers"', APP)
    def test_table_actions_have_separate_full_width_row(self):
        start=APP.index('    def table_page(')
        end=APP.index('\n    def delete_selected_record',start)
        method=APP[start:end]
        self.assertIn('action_bar=ttk.Frame(parent',method)
        self.assertIn('pack(fill="both",expand=True',method)
        self.assertIn('action_bar.bind("<Configure>",reflow_actions,add="+")',method)
        self.assertIn('search_var=tk.StringVar()',method)
        self.assertIn('action_bar.pack(fill="x",padx=8,pady=(2,6))',method)
if __name__=='__main__': unittest.main(verbosity=2)
