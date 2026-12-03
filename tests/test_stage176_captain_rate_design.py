import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Stage176CaptainRateDesignTests(unittest.TestCase):
    def test_release_version_is_consistent(self):
        version=(ROOT/'VERSION.txt').read_text().strip()
        installer=(ROOT/'installer'/'OarSailPro.iss').read_text(encoding='utf-8-sig')
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertRegex(version,r'^71\.\d+\.\d+$')
        self.assertIn(f'#define MyAppVersion "{version}"',installer)
        self.assertIn('APP_VERSION = current_app_version()',app)
    def test_form_has_branded_shell_five_rows_launch_and_live_total(self):
        src=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        start=src.index('    def open_kayak_captain_rate_dialog(')
        end=src.index('\n    def reception_rowing_menu(',start)
        form=src[start:end]
        for marker in ('OARSAIL PLATINUM 2026','for idx in range(5):','كابتن اللنش','إجمالي ريت الكباتن','def update_total(*_)','def reset_form():','def print_form():','def save_rates():'):
            self.assertIn(marker,form)
        self.assertIn('text="حفظ ريت الكباتن"',form)
        self.assertIn('state="disabled"',form)  # edit/delete unavailable until a saved record is selected
    def test_manual_rate_saves_as_paid_cash_payment(self):
        src=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        start=src.index('    def open_kayak_captain_rate_dialog(')
        end=src.index('\n    def reception_rowing_menu(',start)
        form=src[start:end]
        self.assertIn('db.record_kayak_captain_rates',form)
        self.assertIn('captain_rates=rates',form)
        self.assertIn('pay_immediately=True',form)
if __name__=='__main__': unittest.main()
