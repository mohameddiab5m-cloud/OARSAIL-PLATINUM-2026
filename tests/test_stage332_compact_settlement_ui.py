from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
DB = (ROOT / 'src' / 'database.py').read_text(encoding='utf-8')


def test_compact_settlement_form_exposes_all_approved_fields_and_actions():
    for label in ('الشركة / المستفيد', 'شهر التسوية YYYY-MM', 'المراكب المستخدمة فعليًا للمستفيد',
                  'إجمالي المراكب المستخدمة فعليًا', 'نسبة الاستحقاق %', 'أيام وجود إيراد كاياك'):
        assert label in APP
    for action in ('"جديد"', '"احسب"', '"اعتماد وصرف نقدي"', '"تعديل"', '"حذف"', '"طباعة"'):
        assert action in APP
    assert 'open_kayak_owner_settlement_form' in APP


def test_captain_form_auto_loads_monthly_rowing_rate_and_autocomplete():
    assert 'def refresh_rowing_amounts(*_):' in APP
    assert 'payroll=db.rowing_monthly_payroll(month_label)' in APP
    assert 'def attach_captain_name_picker(self, widget, values=None):' in APP
    assert 'binder(w, opts or [])' in APP
    assert 'self.attach_captain_name_picker(cb,captain_names)' in APP
    assert 'ROWING_MONTHLY' in APP


def test_owner_bank_data_and_settlement_snapshots_are_migrated_and_persisted():
    for column in ('bank_name', 'bank_account_number', 'bank_account_holder'):
        assert column in DB
    assert 'bank_name_snapshot' in DB
    assert 'bank_account_number_snapshot' in DB
    assert 'bank_account_holder_snapshot' in DB


def test_compact_settlement_preview_uses_exact_owner_boat_days_and_has_exit():
    start = APP.index("def open_kayak_owner_settlement_form")
    end = APP.index("def show_kayak_owner_statement", start)
    source = APP[start:end]
    assert 'owner_boats = [b for b in summary_data["boats"]' in source
    assert 'day_rate = float(summary_data["net_revenue"]) / total_boat_days' in source
    assert 'أيام وجود إيراد كاياك' in source
    assert 'text="إغلاق", command=win.destroy' in source
    assert 'win.protocol("WM_DELETE_WINDOW", win.destroy)' in source
