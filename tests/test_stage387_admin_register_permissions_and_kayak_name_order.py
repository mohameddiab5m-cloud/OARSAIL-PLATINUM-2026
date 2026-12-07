from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
import security_adapter as sec

APP=(ROOT/'src'/'app.py').read_text(encoding='utf-8')

def test_admin_can_open_legacy_staff_route_through_advances_alias(tmp_path):
    path=tmp_path/'roles.sqlite'
    conn=db.get_connection(path)
    db.initialize(path)
    uid=sec.create_first_admin(conn,'admin_stage387','مدير النظام','StrongPassword#2026')
    assert sec.allowed(conn,uid,'staff','view')
    assert sec.allowed(conn,uid,'staff','edit')
    conn.close()

def test_advances_register_uses_real_view_and_edit_permissions():
    block=APP.split('def show_staff_advances_register(self, open_new=False):',1)[1].split('def show_staff_settlement_center(self):',1)[0]
    assert 'self.authorize("advances", "view")' in block
    assert block.count('self.authorize("advances", "edit")') >= 2
    assert 'self.can_write()' not in block

def test_boat_rental_register_uses_expense_edit_permission_for_mutations():
    block=APP.split('def show_boat_rental_expense_register(self, open_new=False):',1)[1].split('def add_collection(self):',1)[0]
    assert block.count('self.authorize("expenses", "edit")') >= 2
    assert 'self.can_write()' not in block

def test_kayak_name_dropdown_starts_with_cash_then_waffarha_then_real_names():
    assert 'kayak_name_defaults=["عملاء كاياك نقدي","عملاء كاياك وفرها"] if is_kayak else []' in APP
    assert '"عملاء كاياك تريبس"' not in APP
    assert 'name_suggestions=(kayak_name_defaults+sorted(remaining_customer_names,key=str.casefold))' in APP
