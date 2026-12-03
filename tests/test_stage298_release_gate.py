from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_release_version_is_consistent():
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    assert version

    assert "APP_STAGE = 369" in app
    assert f'#define MyAppVersion "{version}"' in installer
    assert f"AppVersion={version}" in installer

def test_windows_batch_entrypoints_have_no_utf8_bom():
    for name in ("build_windows.bat", "RUN_FINAL_WINDOWS_RELEASE.bat"):
        assert not (ROOT / name).read_bytes().startswith(b"\xef\xbb\xbf")

def test_direct_registration_uses_current_name_suggestions():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    block = app.split("def open_direct_activity_registration", 1)[1].split("def daily_operations_page", 1)[0]
    assert "name_suggestions=" in block
    assert 'name_box.configure(state="normal", values=name_suggestions)' in block
    assert "cs.segment_code=?" in block
