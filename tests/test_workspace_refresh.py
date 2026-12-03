import unittest
from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / 'src' / 'app.py').read_text(encoding='utf-8')

class WorkspaceRefreshTests(unittest.TestCase):
    def test_workspace_route_is_remembered(self):
        self.assertIn('self.current_workspace_title = title', APP)
        self.assertIn('self.current_workspace_kind = kind', APP)

    def test_refresh_uses_current_workspace_not_legacy_notebook(self):
        start = APP.index('    def refresh_current(self):')
        end = APP.index('\n    def add_reservation(self):', start)
        method = APP[start:end]
        self.assertIn('self.open_workspace_page(title,kind)', method)
        self.assertNotIn('self.tabs', method)

    def test_master_record_status_change_requires_edit_permission(self):
        self.assertIn('if not self.authorize(module_for_kind,"edit"):', APP)
        self.assertIn('security.audit(c,self.user["user_id"],"ACTIVATE" if new_value else "DEACTIVATE"', APP)
        self.assertIn('c.commit()', APP)

if __name__ == '__main__':
    unittest.main()
