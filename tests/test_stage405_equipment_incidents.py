import os
import tempfile

import database as db


def _db_path():
    fd, path = tempfile.mkstemp(suffix='.sqlite')
    os.close(fd)
    os.unlink(path)
    db.initialize(path)
    return path


def test_incident_draft_links_existing_asset_and_does_not_dispose_it():
    path = _db_path()
    try:
        with db.get_connection(path) as conn:
            asset = conn.execute("SELECT asset_id, quantity FROM fixed_assets WHERE is_active=1 LIMIT 1").fetchone()
        result = db.create_equipment_incident({
            "incident_date": "2026-12-06", "party_name": "عميل اختبار",
            "asset_id": asset[0], "quantity": 1, "compensation_due": 500,
            "compensation_received": 500, "description": "فقد مجداف أثناء النشاط"
        }, path=path)
        assert result["incident_id"] == 1
        assert result["net_uncollected"] == 0
        assert result["accounting_status"] == "PENDING_REVIEW"
        with db.get_connection(path) as conn:
            after = conn.execute("SELECT quantity,is_active FROM fixed_assets WHERE asset_id=?", (asset[0],)).fetchone()
        assert after[0] == asset[1]
        assert after[1] == 1
        report = db.equipment_incident_report(path=path)
        assert report["count"] == 1
        assert report["total_due"] == 500
        assert report["total_received"] == 500
    finally:
        if os.path.exists(path):
            os.unlink(path)


def test_incident_rejects_received_more_than_due():
    path = _db_path()
    try:
        with db.get_connection(path) as conn:
            asset = conn.execute("SELECT asset_id FROM fixed_assets WHERE is_active=1 LIMIT 1").fetchone()
        try:
            db.create_equipment_incident({
                "incident_date": "2026-12-06", "party_name": "عميل اختبار",
                "asset_id": asset[0], "quantity": 1, "compensation_due": 300,
                "compensation_received": 500, "description": "اختبار تحقق"
            }, path=path)
        except ValueError as exc:
            assert "قيمة التعويض" in str(exc)
        else:
            raise AssertionError("Expected received amount validation")
    finally:
        if os.path.exists(path):
            os.unlink(path)
