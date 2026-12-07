from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
DB = (ROOT / "src" / "database.py").read_text(encoding="utf-8")


def test_captain_rate_report_is_reachable_from_main_navigation():
    assert '("كشف ريتات وأجور الكباتن","captain_rates",self.show_kayak_captain_rates)' in APP
    assert 'recent_action_button("فتح ريت الكباتن",self.show_kayak_captain_rates,True)' in APP


def test_period_report_has_date_range_summary_and_operation_details():
    block = APP.split("def show_kayak_captain_rates", 1)[1].split("def show_rowing_monthly_report", 1)[0]
    for phrase in ("من تاريخ", "إلى تاريخ", "ملخص الريت التشغيلي والصرف", "سجلات الريت التفصيلية",
                   "تاريخ الريت", "اسم الكابتن", "إجمالي الريت التشغيلي", "إجمالي الصرف النقدي",
                   "عرض / تحديث الكشف", "تصدير تفاصيل Excel", "طباعة / PDF التفاصيل"):
        assert phrase in block
    assert "db.captain_wage_period_summary(d1,d2)" in block
    assert "WHERE date(COALESCE(k.rate_date,r.revenue_date)) BETWEEN date(?) AND date(?)" in block


def test_period_summary_combines_kayak_and_rowing_without_creating_transactions():
    assert "def captain_wage_period_summary(date_from, date_to" in DB
    block = DB.split("def captain_wage_period_summary", 1)[1].split("def ", 1)[0]
    assert "kayak_operation_captains" in block
    assert "rowing_monthly_report(date_from,date_to,path)" in block
    assert "'activity':'الكاياك'" in block
    assert "item['activity']='التجديف'" in block
    assert "'remaining_amount':0.0" in block
