from pathlib import Path
import unittest
import re
ROOT=Path(__file__).resolve().parents[1]
class Stage177ReleaseConsistencyTests(unittest.TestCase):
    def test_windows_build_banner_reads_version_file(self):
        build=(ROOT/"build_windows.bat").read_text(encoding="utf-8")
        self.assertIn("set /p APP_VERSION=<VERSION.txt",build)
        stage_match = re.search(r"echo Version %APP_VERSION% - Stage (\d+)", build)
        self.assertIsNotNone(stage_match, "Build script must print its stage number")
        current_stage = stage_match.group(1)
        self.assertIn(f"Stage{current_stage} / {(ROOT/'VERSION.txt').read_text(encoding='utf-8').strip()}", (ROOT/'BUILD_WINDOWS_11_AR.txt').read_text(encoding='utf-8'))
        self.assertNotIn("Version 71.9.48 - Stage 169",build)
    def test_windows_documentation_matches_current_source_version(self):
        build_doc=(ROOT/"BUILD_WINDOWS_11_AR.txt").read_text(encoding="utf-8")
        handoff=(ROOT/"WINDOWS_RELEASE_HANDOFF_AR.md").read_text(encoding="utf-8")
        version=(ROOT/"VERSION.txt").read_text(encoding="utf-8").strip()
        stage_match = re.search(r"echo Version %APP_VERSION% - Stage (\d+)", (ROOT/"build_windows.bat").read_text(encoding="utf-8-sig"))
        self.assertIsNotNone(stage_match)
        stage = stage_match.group(1)
        self.assertIn(f"Stage{stage} / {version}", build_doc)
        self.assertIn(f"Stage{stage} / {version}", handoff)
        self.assertNotIn("Stage169 / 71.9.49", build_doc)
        self.assertNotIn("Stage169 / 71.9.48", handoff)

    def test_recent_revenue_title_shapes_arabic_before_display(self):
        app=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
        self.assertIn('recent_title.set(rtl_text(f"آخر إيرادات {activity_title} بتاريخ {display_user_date(day_iso)}"))',app)
if __name__=="__main__": unittest.main()
