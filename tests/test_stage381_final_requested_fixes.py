from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
DB=(ROOT/"src"/"database.py").read_text(encoding="utf-8")

def test_kayak_direct_form_uses_one_operation_date_and_price_times_people():
    block=APP.split("def open_direct_activity_registration",1)[1].split("def daily_operations_page",1)[0]
    assert "تاريخ نزول المياه" not in block
    assert 'field(content,"تاريخ العملية",date_var' in block
    assert 'field(content,"سعر الكاياك للفرد",unit_price_var' in block
    assert 'gross=round(float(unit_price_var.get() or 0)*max(1,int(participants_var.get() or 1))+float(direct_amount_var.get() or 0),2)' in block
    assert 'operation_date=parse_user_date(date_var.get(),"تاريخ العملية")' in block

def test_direct_form_fields_are_compact_and_payment_channels_aligned():
    assert 'font=("Segoe UI",9)' in APP
    assert 'width=12,bg="white"' in APP
    assert 'wraplength=155,height=2' in APP

def test_customer_and_captain_name_search_waits_for_two_characters():
    assert 'self.attach_prefix_search(name_box, name_suggestions)' in APP
    picker=APP.split("def attach_prefix_search",1)[1].split("def dialog",1)[0]
    assert 'if len(typed)<2:' in picker
    assert 'widget.event_generate("<Down>")' not in picker
    assert 'widget.set(typed)' in picker or 'delete(0, \"end\")' not in picker
    for alias in ('"حكزة","حمزة"','"حكزه","حمزة"'):
        assert alias in APP

def test_expense_and_revenue_registers_are_sorted_by_date_and_show_daily_totals():
    assert 'ORDER BY e.expense_date DESC,e.expense_id DESC' in APP
    assert 'ORDER BY r.revenue_date DESC,r.revenue_id DESC' in APP
    assert 'إجمالي المصروفات اليومية' in APP
    assert 'إجمالي اليوم' in APP

def test_all_print_preview_and_excel_exports_use_academy_logo():
    assert APP.count('oarsail_report_logo.png') >= 3
    assert 'openpyxl.drawing.image' in APP
    assert (ROOT/"assets"/"oarsail_report_logo.png").is_file()

def test_stage_and_installer_identity_and_required_setup_name_are_consistent():
    installer=(ROOT/"installer"/"OarSailPro.iss").read_text(encoding="utf-8-sig")
    build=(ROOT/"build_windows.bat").read_text(encoding="utf-8-sig")
    run=(ROOT/"RUN_FINAL_WINDOWS_RELEASE.bat").read_text(encoding="utf-8-sig")
    assert (ROOT/"VERSION.txt").read_text().strip()=="71.9.181"
    assert 'APP_STAGE = 406' in APP
    assert '#define MyAppVersion "71.9.181"' in installer
    assert 'OutputBaseFilename=OARSAIL_PLATINUM_2026_Setup' in installer
    assert 'release\\OARSAIL_PLATINUM_2026_Setup.exe' in build
    assert 'release\\OARSAIL_PLATINUM_2026_Setup.exe' in run
