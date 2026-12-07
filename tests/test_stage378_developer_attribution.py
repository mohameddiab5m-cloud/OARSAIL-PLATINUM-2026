from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_developer_attribution_is_present_in_startup_home_and_about():
    app = (ROOT / 'src' / 'app.py').read_text(encoding='utf-8')
    assert 'إعداد وتصميم وتطوير: محمد دياب' in app
    assert '01002306665' in app
    assert '01108018138' in app
    assert 'def show_about_program(self):' in app
    assert '("حول البرنامج",self.show_about_program)' in app


def test_copyright_documentation_and_release_version_are_aligned():
    notice = (ROOT / 'COPYRIGHT_NOTICE.txt').read_text(encoding='utf-8')
    dossier = (ROOT / 'docs' / 'copyright_dossier_ar.md').read_text(encoding='utf-8')
    assert 'محمد دياب' in notice and '01002306665' in notice and '01108018138' in notice
    assert '71.9.161' in dossier
    assert (ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip() == '71.9.181'
    installer = (ROOT / 'installer' / 'OarSailPro.iss').read_text(encoding='utf-8-sig')
    assert '#define MyAppVersion "71.9.181"' in installer
    assert 'AppVersion=71.9.181' in installer
