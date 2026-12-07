from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_optional_national_id_migration_and_blank_records(tmp_path):
    path = tmp_path / "optional_national_id.sqlite"
    db.initialize(path)
    with db.get_connection(path) as conn:
        for table in ("captains", "staff_members", "suppliers", "academy_shareholders"):
            columns = {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}
            assert "national_id" in columns
        conn.execute("INSERT INTO captains(captain_name) VALUES(?)", ("كابتن اختبار",))

    db.add_staff_member({"full_name": "عامل اختبار", "staff_type": "عامل", "job_title": "عامل",
                         "wage_type": "يومي", "agreed_wage": 0}, None, path)
    db.add_supplier({"supplier_name": "مورد اختبار"}, None, path)
    db.save_academy_shareholder({"full_name": "عضو اختبار", "member_type": "عضو مجلس إدارة",
                                 "share_count": 0, "share_value": 0}, None, None, path)
    with db.get_connection(path) as conn:
        for table, key, name in (("captains", "captain_name", "كابتن اختبار"),
                                 ("staff_members", "full_name", "عامل اختبار"),
                                 ("suppliers", "supplier_name", "مورد اختبار"),
                                 ("academy_shareholders", "full_name", "عضو اختبار")):
            assert conn.execute(f'SELECT national_id FROM "{table}" WHERE "{key}"=?', (name,)).fetchone()[0] is None


def test_optional_national_id_is_available_in_all_entry_and_edit_forms():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert app.count("الرقم القومي (اختياري)") >= 8
    database = (ROOT / "src" / "database.py").read_text(encoding="utf-8")
    assert '"national_id"' in database


def test_boat_lessor_entry_exposes_optional_national_id_and_saves_it_to_supplier_master():
    app = (ROOT / "src" / "app.py").read_text(encoding="utf-8")
    assert '("national_id","الرقم القومي للمؤجر (اختياري)","text",None,"")' in app
    assert '\"lessor_national_id\":v[\"national_id\"]' in app
    database = (ROOT / "src" / "database.py").read_text(encoding="utf-8")
    assert 'national_id=str(data.get("lessor_national_id") or "").strip() or None' in database
    assert '"national_id":national_id' in database
