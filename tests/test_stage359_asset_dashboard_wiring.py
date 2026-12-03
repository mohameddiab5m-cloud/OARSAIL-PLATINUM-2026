from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_asset_statistics_is_linked_from_assets_workspace_and_main_menu():
    app = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
    assert 'إحصائية الأصول والمعدات والعهد' in app
    assert 'self.show_fixed_asset_statistics' in app
    assert 'def show_fixed_asset_statistics(self):' in app

def test_windows_build_keeps_published_setup_until_candidate_is_verified():
    build = (ROOT / 'build_windows.bat').read_text(encoding='utf-8-sig')
    assert 'release\\staging' in build
    assert '--setup-path "release\\staging\\OARSAIL_PLATINUM_2026_Setup.exe"' in build
    assert 'Existing published Setup.exe was preserved' in build
    assert 'del /q "release\\OARSAIL_PLATINUM_2026_Setup.exe"' not in build
