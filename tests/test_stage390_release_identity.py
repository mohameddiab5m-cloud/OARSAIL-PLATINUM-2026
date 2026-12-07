from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]

def test_current_release_identity_is_aligned_across_app_installer_and_windows_handoff():
    version = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    installer = (ROOT / "installer" / "OarSailPro.iss").read_text(encoding="utf-8-sig")
    build = (ROOT / "build_windows.bat").read_text(encoding="utf-8-sig")
    launcher = (ROOT / "RUN_FINAL_WINDOWS_RELEASE.bat").read_text(encoding="utf-8-sig")
    handoff = (ROOT / "WINDOWS_RELEASE_HANDOFF_AR.md").read_text(encoding="utf-8")
    stage_match = re.search(r"^APP_STAGE\s*=\s*(\d+)", app, re.MULTILINE)
    assert stage_match and stage_match.group(1) == "406"
    assert version == "71.9.181"
    assert f'return "{version}"' in app
    assert f'#define MyAppVersion "{version}"' in installer
    assert f"AppVersion={version}" in installer
    assert "APP_STAGE = 406" in build and "Stage 406" in build
    assert "Stage406" in launcher
    assert f"Stage406 / {version}" in handoff
