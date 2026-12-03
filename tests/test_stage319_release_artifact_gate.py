from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_application_installer_and_build_stage_are_aligned():
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    build = (ROOT / "build_windows.bat").read_text(encoding="utf-8-sig")
    assert version

    assert 'APP_VERSION = current_app_version()' in app
    assert f'return "{version}"' in app
    assert f'#define MyAppVersion "{version}"' in installer
    assert f"AppVersion={version}" in installer
    stage_match = re.search(r"APP_STAGE = (\d+)", app)
    build_match = re.search(r"echo Version %APP_VERSION% - Stage (\d+)", build)
    assert stage_match and build_match
    assert stage_match.group(1) == build_match.group(1)


def test_windows_build_fails_if_exe_setup_or_complete_app_bundle_is_missing():
    build = (ROOT / "build_windows.bat").read_text(encoding="utf-8-sig")
    for required in (
        'dist\\OarSailPro\\OarSailPro.exe',
        'release\\OarSailPro_Windows_x64.zip',
        'release\\OARSAIL_PLATINUM_2026_Setup.exe',
        'python verify_windows_release.py',
    ):
        assert required in build
    verifier = (ROOT / "verify_windows_release.py").read_text(encoding="utf-8")
    assert 'app_zip = root / "release" / "OarSailPro_Windows_x64.zip"' in verifier
    assert "archive.testzip()" in verifier
    assert "is_64bit_windows_pe(app_exe)" in verifier


def test_staff_and_treasury_custom_windows_have_close_or_cancel_actions():
    source = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    for method, label in (
        ("show_forms_print_center", 'text="إغلاق"'),
        ("show_treasury_vouchers", 'text="إغلاق"'),
        ("show_staff_center", 'text="إغلاق"'),
    ):
        start = source.index(f"    def {method}(")
        next_method = source.find("\n    def ", start + 5)
        body = source[start: next_method if next_method >= 0 else len(source)]
        assert label in body, method
