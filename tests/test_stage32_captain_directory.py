import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db

class CaptainDirectoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'captains.sqlite'
        db.initialize(self.path)
    def tearDown(self): self.tmp.cleanup()

    def test_captain_directory_query_includes_active_and_inactive_records(self):
        with db.get_connection(self.path) as c:
            c.execute("INSERT INTO captains(captain_name,phone,is_active) VALUES('كابتن نشط','01000000001',1)")
            c.execute("INSERT INTO captains(captain_name,phone,is_active) VALUES('كابتن موقوف','01000000002',0)")
            rows = c.execute("SELECT captain_id,captain_name,phone,is_active FROM captains ORDER BY captain_name").fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual({r['captain_name'] for r in rows}, {'كابتن نشط','كابتن موقوف'})

    def test_captain_directory_menu_opens_registered_list_not_add_dialog(self):
        source = (Path(__file__).resolve().parents[1] / 'src' / 'app.py').read_text(encoding='utf-8')
        self.assertIn('قائمة الكباتن المسجلين', source)
        self.assertIn('lambda:self.open_workspace_page("سجل الكباتن","captains")', source)
        self.assertIn('"إضافة كابتن جديد",self.manage_captains', source)

if __name__ == '__main__': unittest.main()
