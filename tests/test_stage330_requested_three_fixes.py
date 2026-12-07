from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_rowing_monthly_amount_fields_auto_fill_from_recorded_session_rates():
    source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    assert 'أجر التجديف الشهري فقط' in source and 'أجر الكاياك يُصرف نقدًا تلقائيًا عند تسجيل ريت كل عملية' in source
    assert 'payroll=db.rowing_monthly_payroll(month_label)' in source
    assert 'av.set(f"{amount:.2f}")' in source
    assert 'لا يُنشأ قيد مديونية أثناء تسجيل الجلسات' in source


def test_rowing_monthly_payout_is_linked_to_expense_register_and_report_avoids_double_count():
    source=(ROOT/'src'/'database.py').read_text(encoding='utf-8')
    assert 'صرف أجور كباتن التجديف الشهرية نقدًا - ' in source
    assert 'expense_id,notes,created_by,payment_account_code' in source
    assert 'NOT EXISTS(SELECT 1 FROM captain_payments p WHERE p.expense_id=e.expense_id)' in source

def test_boards_report_shows_live_period_calculation_before_saved_settlement():
    source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    assert 'period_summary=db.kayak_owner_month_summary(d1,d2,path=db.DB_PATH)' in source
    assert 'المستحق التقديري غير المعتمد' in source

def test_fixed_asset_register_labels_date_and_value_clearly():
    source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    assert 'تاريخ الورود / الاقتناء' in source
    assert 'تكلفة الاقتناء (جنيه)' in source
    assert 'القيمة السوقية الحالية (جنيه)' in source


def test_stage330_release_identity_matches_application_build_and_installer():
    app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
    build=(ROOT/'build_windows.bat').read_text(encoding='utf-8-sig')
    installer=(ROOT/'installer'/'OarSailPro.iss').read_text(encoding='utf-8-sig')
    version=(ROOT/'VERSION.txt').read_text(encoding='utf-8').strip()
    import re
    stage_match=re.search(r'^APP_STAGE\s*=\s*(\d+)', app, re.M)
    assert stage_match, 'Application stage is missing'
    stage=stage_match.group(1)
    assert f'Stage {stage}' in build, 'Build script stage is not aligned with the application'
    assert f"APP_STAGE = {stage}" in build, 'Build preflight does not validate the current application stage'
    assert f'#define MyAppVersion "{version}"' in installer
