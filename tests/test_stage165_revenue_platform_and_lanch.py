from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "src" / "app.py"


def test_platform_selection_maps_each_platform_to_its_own_accounting_code():
    source = APP.read_text(encoding="utf-8")
    assert '{"وفرها":"WAFFARHA", "طلبات":"TALABAT", "Tribs":"TRIBS"}[platform_var.get()]' in source
    assert 'platform_code="TALABAT" if platform_var.get()=="طلبات" else "TRIBS"' not in source


def test_lanch_remains_supported_and_is_visible_as_a_revenue_tile():
    source = APP.read_text(encoding="utf-8")
    assert '"LANCH": "اللانش"' in source
    source_panel = source.split("source_buttons = [", 1)[1].split("]", 1)[0]
    assert '"LANCH"' in source_panel
    assert source_panel.count('(') == 9
