from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')


def test_staff_center_exposes_advances_and_final_settlement_workspace():
    assert 'show_staff_settlement_center' in APP
    assert 'السلف والمخالصة' in APP
    assert 'إنشاء مخالصة' in APP
    assert 'صرف كلي / جزئي' in APP


def test_staff_advance_form_links_to_internal_staff_id():
    assert 'staff_by_name.get(name)' in APP
    assert '"staff_id":staff_id' in APP
    assert '"beneficiary_type":category' in APP


def test_final_settlement_ui_uses_database_posting_and_receipt_functions():
    assert 'db.create_staff_final_settlement(' in APP
    assert 'db.pay_staff_final_settlement(' in APP
    assert 'db.get_staff_final_settlement_report(int(sel[0]))' in APP
