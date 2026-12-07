from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_maintenance_request_persists_all_print_form_details():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"maintenance.sqlite"
        db.initialize(path)
        import security_adapter as security
        with db.get_connection(path) as c:
            security.create_first_admin(c,"maint_admin","مدير الاختبار","Maintenance#2026Strong")
            uid=c.execute("SELECT user_id FROM users WHERE username='maint_admin'").fetchone()[0]
        rid=db.add_maintenance_request({
            "request_date":"2026-11-30","equipment_name":"مركب كاياك 12",
            "equipment_code":"BRD-12","fault_description":"شرخ في البدن",
            "requester_name":"مشرف التشغيل","proposed_amount":1250,
            "required_parts":"راتنج وألياف زجاجية","technical_notes":"يلزم الفحص قبل الإصلاح"
        },uid,path)
        row=db.maintenance_requests_list(path)[0]
        assert row["request_id"]==rid
        assert row["equipment_name"]=="مركب كاياك 12"
        assert row["proposed_amount"]==1250
        assert row["manager_approval"]=="PENDING"
        assert row["board_approval"]=="PENDING"


def test_refund_source_actual_date_column_is_migrated():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"refund_date.sqlite"
        db.initialize(path)
        with db.get_connection(path) as c:
            cols={r["name"] for r in c.execute("PRAGMA table_info(refunds)")}
        assert "source_revenue_date" in cols
