from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class WindowsPackagingConfigTests(unittest.TestCase):
    def test_source_runner_installs_access_runtime_dependency(self):
        runner = (ROOT / 'run_windows.bat').read_text(encoding='utf-8')
        requirements = (ROOT / 'requirements-runtime.txt').read_text(encoding='utf-8')
        self.assertIn('requirements-runtime.txt', runner)
        self.assertIn('pyodbc', requirements)
        self.assertIn('openpyxl', requirements)

    def test_pyinstaller_collects_pyodbc(self):
        script = (ROOT / 'build_windows.bat').read_text(encoding='utf-8')
        self.assertIn('--collect-all pyodbc', script)
        self.assertIn('--hidden-import pyodbc', script)

    def test_pyinstaller_bundles_fixed_asset_inventory_review_seed(self):
        script = (ROOT / 'build_windows.bat').read_text(encoding='utf-8')
        database = (ROOT / 'src' / 'database.py').read_text(encoding='utf-8')
        self.assertIn('--add-data "data;data"', script)
        self.assertIn('data" / "asset_inventory_review_seed.json"', database)
        self.assertTrue((ROOT / 'data' / 'asset_inventory_review_seed.json').is_file())

    def test_build_runs_pytest_suite_and_declares_pytest_dependency(self):
        script = (ROOT / 'build_windows.bat').read_text(encoding='utf-8')
        requirements = (ROOT / 'requirements-build.txt').read_text(encoding='utf-8')
        self.assertIn('python run_tests_sharded.py', script)
        runner = (ROOT / 'run_tests_sharded.py').read_text(encoding='utf-8')
        self.assertIn('SHARD_COUNT = 4', runner)
        self.assertIn('FILES_PER_BATCH = 5', runner)
        self.assertIn('subprocess.Popen(', runner)
        self.assertIn('process.wait()', runner)
        self.assertIn('TemporaryFile', runner)
        self.assertIn('sequentially', runner)
        self.assertIn('pytest', requirements)
        self.assertNotIn('python -m unittest discover', script)

    def test_windows_handoff_uses_current_release_version(self):
        guide = (ROOT / 'docs' / 'WINDOWS_RELEASE_HANDOFF_AR.md').read_text(encoding='utf-8')
        version=(ROOT / "VERSION.txt").read_text(encoding="utf-8").strip()
        build=(ROOT / "build_windows.bat").read_text(encoding="utf-8")
        import re
        match=re.search(r"echo Version %APP_VERSION% - Stage (\d+)",build)
        self.assertIsNotNone(match)
        self.assertIn(version,guide)
        self.assertIn(f"Stage{match.group(1)}",guide)
        self.assertNotIn('71.7.4', guide)


    def test_final_release_launcher_and_handoff_use_current_stage(self):
        import re
        app = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
        build = (ROOT / 'build_windows.bat').read_text(encoding='utf-8-sig')
        launcher = (ROOT / 'RUN_FINAL_WINDOWS_RELEASE.bat').read_text(encoding='utf-8-sig')
        guide = (ROOT / 'docs' / 'WINDOWS_RELEASE_HANDOFF_AR.md').read_text(encoding='utf-8')
        stage = re.search(r'APP_STAGE = (\d+)', app).group(1)
        version = (ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip()
        self.assertIn(f'Stage{stage}', launcher)
        self.assertIn(f'Stage{stage}', guide)
        self.assertIn(version, guide)
        self.assertNotIn('Stage363 / 71.9.145', launcher + guide)
        self.assertIn(f'Stage {stage}', build)

    def test_build_requires_python_311_x64(self):
        script = (ROOT / 'build_windows.bat').read_text(encoding='utf-8')
        self.assertIn('sys.version_info[:2]==(3,11)', script)
        self.assertIn('struct.calcsize(\'P\')*8==64', script)

    def test_build_fails_when_inno_setup_is_missing(self):
        script = (ROOT / 'build_windows.bat').read_text(encoding='utf-8')
        self.assertIn('if not defined ISCC', script)
        self.assertIn('Install Inno Setup 6', script)
        self.assertIn('exit /b 1', script)

    def test_installer_does_not_bundle_user_database(self):
        installer = (ROOT / 'installer' / 'OarSailPro.iss').read_text(encoding='utf-8-sig')
        database = (ROOT / 'src' / 'database.py').read_text(encoding='utf-8')
        self.assertIn('DefaultDirName={autopf}\\OARSAIL PLATINUM 2026', installer)
        self.assertIn('Path(sys.executable).resolve().parent', database)
        self.assertNotIn('DATA\\OarSailPro.sqlite', '\n'.join(line for line in installer.splitlines() if not line.lstrip().startswith(';')))
        self.assertIn('LOCALAPPDATA', database)

    def test_post_build_verifier_checks_both_artifacts_and_hashes(self):
        verifier = (ROOT / 'verify_windows_release.py').read_text(encoding='utf-8')
        self.assertIn("OARSAIL_PLATINUM_2026_Setup.exe", verifier)
        self.assertIn("OarSailPro.exe", verifier)
        self.assertIn('hashlib.sha256()', verifier)
        self.assertIn('verify_seed(seed)', verifier)
        self.assertIn('is_64bit_windows_pe(app_exe)', verifier)
        self.assertIn('is_valid_windows_pe(setup_exe)', verifier)
        self.assertIn('SHA256SUMS.txt', verifier)

    def test_build_invokes_post_build_verifier(self):
        script = (ROOT / 'build_windows.bat').read_text(encoding='utf-8')
        self.assertIn('verify_windows_release.py', script)
        self.assertIn('if errorlevel 1 (', script)
        self.assertIn('goto :fail', script)
        self.assertIn('ERROR: Release verification failed.', script)

    def test_handoff_distinguishes_hash_check_from_acceptance_test(self):
        guide = (ROOT / 'docs' / 'WINDOWS_RELEASE_HANDOFF_AR.md').read_text(encoding='utf-8')
        self.assertIn('لا يختبر تشغيل الواجهة الرسومية', guide)
        self.assertIn('إعادة التثبيت', guide)


    def test_hidden_launcher_build_does_not_wait_on_pause(self):
        script = (ROOT / 'build_windows.bat').read_text(encoding='utf-8-sig')
        self.assertNotIn('pause', script.lower())
        self.assertIn('exit /b 0', script.lower())

    def test_installer_defaults_to_arabic_language(self):
        installer = (ROOT / 'installer' / 'OarSailPro.iss').read_text(encoding='utf-8-sig')
        self.assertIn('Name: "arabic"; MessagesFile: "compiler:Languages\\Arabic.isl"', installer)
        self.assertIn('ShowLanguageDialog=no', installer)

    def test_expected_setup_filename_is_consistent(self):
        script = (ROOT / 'build_windows.bat').read_text(encoding='utf-8')
        installer = (ROOT / 'installer' / 'OarSailPro.iss').read_text(encoding='utf-8')
        self.assertIn('release\\OARSAIL_PLATINUM_2026_Setup.exe', script)
        self.assertIn('OutputBaseFilename=OARSAIL_PLATINUM_2026_Setup', installer)

if __name__ == '__main__':
    unittest.main()
