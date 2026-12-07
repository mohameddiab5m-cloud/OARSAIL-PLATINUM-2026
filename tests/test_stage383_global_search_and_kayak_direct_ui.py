from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')

def test_standard_subwindows_install_shared_search_button_and_ctrl_f():
    assert 'def _oar_install_search_bar(self):' in APP
    assert 'text="بحث"' in APP
    assert '<Control-f>' in APP
    assert 'tree.detach(iid)' in APP and 'tree.reattach(iid' in APP

def test_kayak_form_has_separate_direct_amount_and_counts_it_in_gross():
    assert 'field(content,"مبلغ ديركت إضافي",direct_amount_var,row+1,0,14)' in APP
    assert 'max(1,int(participants_var.get() or 1))+float(direct_amount_var.get() or 0)' in APP

def test_customer_special_names_are_first_and_remaining_names_sorted_without_duplicates():
    assert 'remaining_customer_names=(set(recent_customer_names)|set(customer_map))-set(kayak_name_defaults)' in APP
    assert 'name_suggestions=(kayak_name_defaults+sorted(remaining_customer_names,key=str.casefold))' in APP


def test_shared_table_page_resolves_kind_before_rendering_rows():
    block=APP.split('def table_page(self,parent,columns,rows,actions,title):',1)[1].split('def ',1)[0]
    assert 'kind=getattr(self,"current_workspace_kind",None)' in block


def test_prefix_search_preserves_priority_order_for_kayak_control_customers():
    picker=APP.split('def attach_prefix_search(self, widget, values):',1)[1].split('def dialog',1)[0]
    assert 'source=list(dict.fromkeys(str(v) for v in values if str(v)))' in picker
    assert 'source=sorted((str(v) for v in values if str(v)), key=str.casefold)' not in picker
    assert 'kayak_name_defaults+sorted(remaining_customer_names,key=str.casefold)' in APP
