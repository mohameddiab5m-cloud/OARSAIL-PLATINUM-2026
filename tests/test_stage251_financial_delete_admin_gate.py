from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "src" / "app.py").read_text(encoding="utf-8")


def test_financial_source_delete_requires_admin_correction_gate():
    start = APP.index("    def delete_selected_record(self, source_type):")
    end = APP.index("\n    def list_tab(", start)
    block = APP[start:end]
    assert 'if not self.require_admin_correction():' in block
    assert block.index('if not self.require_admin_correction():') < block.index('db.delete_financial_source(')


def test_financial_source_delete_keeps_permission_check_after_admin_gate():
    start = APP.index("    def delete_selected_record(self, source_type):")
    end = APP.index("\n    def list_tab(", start)
    block = APP[start:end]
    assert 'if not self.authorize(permission, "edit"):' in block
