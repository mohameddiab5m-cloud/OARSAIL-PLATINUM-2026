from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")

def test_external_rental_entry_opens_register_once_and_form_as_child():
    block=APP.split("def add_boat_rental_expense(self, parent=None, on_saved=None):",1)[1].split("def show_boat_rental_expense_register(self, open_new=False):",1)[0]
    assert 'return self.show_boat_rental_expense_register(open_new=True)' in block
    assert 'FormDialog(dialog_parent,"تأجير المراكب من الغير – مصروف"' in block
    assert 'dlg.transient(parent)' in block

def test_external_rental_register_keeps_background_locked_and_closes_child_with_parent():
    block=APP.split("def show_boat_rental_expense_register(self, open_new=False):",1)[1].split("def add_collection(self):",1)[0]
    assert 'self.add_boat_rental_expense(parent=win,on_saved=refresh)' in block
    assert 'child.destroy()' in block
    assert 'win.protocol("WM_DELETE_WINDOW",close_register)' in block
    assert 'if open_new: win.after(120,add)' in block

def test_external_rental_register_exposes_admin_delete_and_edit_actions():
    block=APP.split("def show_boat_rental_expense_register(self, open_new=False):",1)[1].split("def add_collection(self):",1)[0]
    assert 'self.authorize("expenses", "edit")' in block
    assert 'db.delete_financial_source("EXPENSE",int(sel[0]),self.user["user_id"],reason=reason.strip())' in block
    assert '("حذف",delete)' in block
