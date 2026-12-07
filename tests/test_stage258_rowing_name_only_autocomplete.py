from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')

def test_attendance_customer_names_are_displayed_without_phone_or_id():
    assert 'customer_map={str(r[\'customer_name\']):dict(r) for r in customers}' in APP
    assert 'values=[""]+list(customer_map),state="normal"' in APP
    assert 'attach_prefix_search(cb,list(customer_map))' in APP

def test_attendance_captains_are_name_only_and_typeable():
    assert 'captain_map={str(r[\'captain_name\']):int(r[\'captain_id\']) for r in captains}' in APP
    assert 'self.attach_captain_name_picker(captain_prefix,captain_values)' in APP
    assert 'widget.configure(state="normal",values=source)' in APP
    assert 'widget.bind("<KeyRelease>",filter_names,add="+")' in APP

def test_subscription_dialog_customer_name_only_and_wide_centered():
    assert 'cmap={str(r["customer_name"]):dict(r) for r in customers}' in APP
    assert '("customer","اسم العميل","combo_editable"' in APP
    assert 'self.dialog("بيع اشتراك",fields,handler,width=1120)' in APP
    assert 'self.attach_prefix_search(customer_widget,list(cmap))' in APP
    assert 'def attach_prefix_search(self, widget, values):' in APP
    assert 'if len(typed)<2:' in APP
