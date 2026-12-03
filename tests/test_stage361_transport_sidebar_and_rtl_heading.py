from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_transport_allowance_has_direct_main_finance_sidebar_entry():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert '("الانتقالات وبدلات المواصلات","↔",self.show_transport_allowance_form)' in source


def test_finance_sidebar_heading_is_wrapped_and_fits_fixed_panel():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert 'height=68,highlightbackground="#64C9F4"' in source
    assert 'font=("Segoe UI",12,"bold")' in source
    assert 'wraplength=178' in source


def test_release_identity_is_stage361():
    assert (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() == "71.9.151"
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert "APP_STAGE = 369" in source
