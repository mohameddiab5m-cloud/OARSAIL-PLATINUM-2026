from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
DB = (ROOT / "src" / "database.py").read_text(encoding="utf-8")


def test_captain_autocomplete_never_forces_first_dropdown_match():
    picker = APP.split("def attach_captain_name_picker", 1)[1].split("def attach_prefix_search", 1)[0]
    generic = APP.split("def attach_prefix_search", 1)[1].split("def dialog", 1)[0]
    assert 'event_generate("<Down>")' not in picker
    assert 'event_generate("<Down>")' not in generic
    assert "self.attach_captain_name_picker(captain_box,options[1:])" in APP
    assert "self.attach_captain_name_picker(launch_box,options[1:])" in APP


def test_rowing_reports_separate_single_sessions_from_multi_session_subscriptions():
    assert 'إيرادات الحصص المنفردة للتجديف' in APP
    assert 'إيرادات الاشتراكات متعددة الحصص للتجديف فقط' in APP
    assert 'إجمالي إيرادات الحصص المنفردة' in APP
    assert 'مبيعات خطط الحصة الواحدة — تصنف حصصًا منفردة' in APP
    fn = DB.split("def rowing_net_revenue_report", 1)[1].split("def daily_activity_net_report", 1)[0]
    assert "sp.sessions_count=1" in fn
    assert "sp.sessions_count>1" in fn
    assert '"single_session_sales_revenue"' in fn
    assert '"subscription_revenue"' in fn


def test_daily_executive_summary_is_available_and_uses_posted_profit_result():
    assert '"ملخص الإدارة العليا اليومي"' in APP
    block = APP.split('if scope_name=="ملخص الإدارة العليا اليومي"', 1)[1].split('elif scope_name=="التقرير المجمع للإيرادات والمصروفات وصافي النتيجة"', 1)[0]
    for phrase in ("إجمالي إيرادات الكاياك", "إجمالي الحصص المنفردة للتجديف",
                   "إيرادات التجديف — اشتراكات متعددة الحصص", "صافي الإيرادات المرحلة",
                   "إجمالي المصروفات المرحلة", "صافي الربح / الخسارة للفترة"):
        assert phrase in block
    assert 'result_net=float(income["net_profit"])' in block
