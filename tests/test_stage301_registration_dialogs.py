from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "src" / "app.py").read_text(encoding="utf-8")


def test_refund_action_opens_dedicated_registration_dialog():
    block = APP.split("    def add_refund(self):", 1)[1].split("    def add_asset(self):", 1)[0]
    assert 'FormDialog(self,"تسجيل استرداد / مردود إيراد"' in block
    assert 'تعذر فتح نموذج المردود' in block
    assert 'db.add_refund(' in block


def test_owner_registration_button_opens_owner_registration_form():
    block = APP.split("        def new_owner():", 1)[1].split("        owner_buttons=", 1)[0]
    assert 'FormDialog(win,"تسجيل صاحب مراكب كاياك جديد"' in block
    assert 'تعذر فتح نموذج تسجيل المالك' in block
    assert 'db.add_kayak_owner(' in block


def test_new_operating_day_button_opens_registration_form_not_only_clear_fields():
    block = APP.split("        def new_operation():", 1)[1].split("        operation_buttons=", 1)[0]
    assert 'FormDialog(win,"تسجيل يوم تشغيل مركب جديد"' in block
    assert 'db.record_kayak_boat_operation(' in block
    assert 'سجل جديد / تفريغ الحقول' not in APP
