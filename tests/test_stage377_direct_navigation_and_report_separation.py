from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")

def test_direct_board_member_entry_is_in_top_navigation_and_home_dashboard():
    assert '("مجلس الإدارة والمستثمرون",self.show_academy_shareholders)' in APP
    assert '("مجلس الإدارة والمستثمرون — مباشر","settings","shareholders_direct")' in APP

def test_direct_kayak_share_and_bank_transfer_buttons_are_wired():
    assert '("حساب نسبة الكاياك — مباشر","journals","kayak_share_direct")' in APP
    assert '("التحويلات بين الحسابات — مباشر","journals","transfer_direct")' in APP
    assert '"kayak_share_direct":self.open_kayak_owner_settlement_form' in APP
    assert '"transfer_direct":self.add_transfer' in APP

def test_staff_management_is_explicitly_direct_and_visible():
    assert '("إضافة العاملين والإداريين — مباشر","♙",self.show_staff_center)' in APP
    assert '("إضافة العاملين والإداريين — مباشر","staff","staff_direct")' in APP
    assert '"staff_direct":self.show_staff_center' in APP

def test_report_center_separates_financial_direct_and_indirect_operations():
    assert '"التقارير المالية والمحاسبية"' in APP
    assert '"تقارير التشغيل المباشر"' in APP
    assert '"تقارير التشغيل غير المباشر والإدارية"' in APP
    assert 'report_category=tk.StringVar(value="التقارير المالية والمحاسبية")' in APP

def test_version_and_stage_are_aligned_for_stage377():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "71.9.181"
    assert "APP_STAGE = 406" in APP
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    assert '#define MyAppVersion "71.9.181"' in installer
    build = (ROOT / "build_windows.bat").read_text(encoding="utf-8-sig")
    assert "Stage 406" in build
