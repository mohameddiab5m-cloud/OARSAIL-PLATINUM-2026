from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
APP=(ROOT/"src"/"app.py").read_text(encoding="utf-8")
class Stage250RevenueSavePrintTests(unittest.TestCase):
    def test_platform_service_id_is_captured_for_successful_save_flow(self):
        self.assertIn('saved_revenue_id=db.add_institutional_service(', APP)
    def test_save_returns_success_or_failure(self):
        self.assertIn('''                    return True
                except Exception as exc:
                    messagebox.showerror("تسجيل الإيراد",str(exc),parent=parent)
                    return False''', APP)
    def test_save_and_print_stops_when_save_fails(self):
        self.assertIn('''            def save_and_print():
                # Never print a receipt when validation or database saving failed.
                if not save_revenue():
                    return
                tree_widget=recent_tree.get("widget")''', APP)
if __name__ == "__main__": unittest.main()
