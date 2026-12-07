from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_application_and_installer_use_the_current_version_file():
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    assert f'#define MyAppVersion "{version}"' in installer
    assert 'resource_path("VERSION.txt")' in app
    assert "APP_VERSION = current_app_version()" in app
    assert "APP_STAGE = 406" in app
    assert "71.9.70" not in app


def test_windows_build_packages_version_and_rebuilds_clean_app_folder():
    build = (ROOT / "build_windows.bat").read_text(encoding="utf-8-sig")
    assert '--add-data "VERSION.txt;."' in build
    assert 'rmdir /s /q "dist\\OarSailPro"' in build
    assert 'rmdir /s /q "build\\OarSailPro"' in build
    stage_match = re.search(r"echo Version %APP_VERSION% - Stage (\d+)", build)
    assert stage_match and stage_match.group(1) == re.search(r"APP_STAGE = (\d+)", (ROOT / "src" / "app.py").read_text(encoding="utf-8")).group(1)


def test_installer_keeps_the_same_upgrade_identity_and_external_user_data():
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    assert "AppId={{EEA10D3C-887D-4C19-AF45-14B3D83EBDF3}" in installer
    assert "DefaultDirName={autopf}\\OARSAIL PLATINUM 2026" in installer
    assert "OarSailPro_CleanStart_2026" in installer
    assert "{app}" in installer
