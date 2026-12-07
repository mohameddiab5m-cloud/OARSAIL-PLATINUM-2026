from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"
TEXT = APP.read_text(encoding="utf-8")


def test_advance_beneficiary_categories_are_roles_not_person_names():
    start = TEXT.index("    def show_staff_advances_register(")
    end = TEXT.index("    def show_staff_settlement_center(", start)
    block = TEXT[start:end]
    for label in ("كابتن", "موظف", "عامل", "عضو مجلس إدارة", "إداري", "فني", "عمالة مؤقتة", "أخرى"):
        assert label in block
    assert '("captain","الكابتن (اختياري)"' not in block
    assert '("staff","العامل / الموظف"' not in block


def test_captain_name_picker_deduplicates_and_filters_by_category():
    start = TEXT.index("    def show_staff_advances_register(")
    end = TEXT.index("    def show_staff_settlement_center(", start)
    block = TEXT[start:end]
    assert "captain_by_name.setdefault(name,item)" in block
    assert 'if category=="كابتن": choices=sorted(captain_map,key=str.casefold)' in block
    assert 'type_widget.bind("<<ComboboxSelected>>",update_names,add="+")' in block


def test_advance_entry_is_modal_child_of_register_and_closes_as_pair():
    start = TEXT.index("    def show_staff_advances_register(")
    end = TEXT.index("    def show_staff_settlement_center(", start)
    block = TEXT[start:end]
    assert 'dlg=FormDialog(win,' in block
    assert 'dlg.transient(win)' in block
    assert 'dlg.protocol("WM_DELETE_WINDOW",lambda:(dlg.destroy(),win.destroy()))' in block
    assert 'win.protocol("WM_DELETE_WINDOW",lambda:(dlg.destroy(),win.destroy())' in block
    assert 'win.after(120,open_entry)' in block


def test_save_and_edit_preserve_staff_link_and_category():
    start = TEXT.index("    def show_staff_advances_register(")
    end = TEXT.index("    def show_staff_settlement_center(", start)
    block = TEXT[start:end]
    assert '"beneficiary_type":category' in block
    assert '"staff_id":staff_id' in block
    assert 'db.update_staff_advance(existing["advance_id"]' in block
    assert 'db.add_staff_advance(payload' in block
