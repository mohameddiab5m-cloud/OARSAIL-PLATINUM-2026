from pathlib import Path
import ast
ROOT=Path(__file__).resolve().parents[1]

def test_stage304_navigation_and_ui_actions_exist():
    source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    assert 'APP_STAGE = 406' in source
    assert 'def show_forms_print_center(self):' in source
    assert 'def show_staff_center(self):' in source
    for label in ('تعديل / إيقاف عامل','تسجيل الحضور والانصراف','كشف الحضور','مسيرات المرتبات والأجور','طباعة الإيصال'):
        assert label in source
    ast.parse(source)

def test_stage304_accounting_separation_and_guardrails():
    source=(ROOT/'src'/'database.py').read_text(encoding='utf-8')
    for token in ('staff_attendance','staff_payroll_runs','staff_payroll_lines','staff_payroll_payments','STAFF_PAYROLL_ACCRUAL','STAFF_PAYROLL_PAYMENT','"208"','"5105"','"5106"'):
        assert token in source
