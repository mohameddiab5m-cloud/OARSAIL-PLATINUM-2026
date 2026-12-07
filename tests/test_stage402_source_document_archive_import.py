import json
import sys
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_all_supplied_documents_are_classified_and_archived_with_integrity(tmp_path, monkeypatch):
    import pytest
    archive_dir = ROOT / "docs" / "source_archive"
    manifest_path = ROOT / "docs" / "source_archive_manifest.json"
    if not manifest_path.is_file() or not archive_dir.is_dir():
        pytest.skip("الأرشيف الأصلي خاص ومحفوظ محليًا، وليس ضمن حزمة GitHub")
    manifest = json.loads((ROOT / "docs" / "source_archive_manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 20
    assert {x["category_code"] for x in manifest} >= {
        "GOVERNANCE", "SHAREHOLDERS", "ASSETS", "CONTRACTS_SITES",
        "TENDERS", "COMPANY_LEGAL", "FINANCIAL_REPORTS"
    }
    for item in manifest:
        assert (ROOT / "docs" / "source_archive" / item["source_filename"]).is_file()
        assert item["source_sha256"]
        assert hashlib.sha256((ROOT / "docs" / "source_archive" / item["source_filename"]).read_bytes()).hexdigest() == item["source_sha256"]
        assert item["program_location"]

    profile = tmp_path / "profile"
    profile.mkdir()
    monkeypatch.setattr(db, "USER_DATA_HOME", profile)
    path = tmp_path / "archive.sqlite"
    db.initialize(path)
    with db.get_connection(path) as conn:
        db._seed_reference_document_archive(conn)
        rows = conn.execute("SELECT document_id,file_path FROM archived_documents").fetchall()
        assert len(rows) == 20
        assert conn.execute("SELECT COUNT(*) FROM document_quality_control").fetchone()[0] == 20
        assert conn.execute("SELECT COUNT(*) FROM document_review_history").fetchone()[0] == 20
        assert conn.execute("SELECT COUNT(*) FROM archived_document_links").fetchone()[0] >= 14
        assert all(Path(row["file_path"]).is_file() for row in rows)
        assert conn.execute("SELECT COUNT(*) FROM document_quality_control WHERE source_kind='DERIVED_QC'").fetchone()[0] == 5


def test_governance_seed_imports_shareholders_and_unverified_board_positions_idempotently(tmp_path):
    path = tmp_path / "governance.sqlite"
    db.initialize(path)
    with db.get_connection(path) as conn:
        db._seed_corporate_governance_records(conn)
        db._seed_corporate_governance_records(conn)
        shareholders = conn.execute("SELECT COUNT(*),SUM(share_count) FROM academy_shareholders WHERE source_key IS NOT NULL").fetchone()
        board = conn.execute("SELECT COUNT(*) FROM board_position_history").fetchone()[0]
        roles = {r[0] for r in conn.execute("SELECT position_code FROM board_position_history")}
        status = {r[0] for r in conn.execute("SELECT DISTINCT verification_status FROM board_position_history")}
        company = conn.execute("SELECT company_name,commercial_register,verification_status FROM company_legal_profile WHERE profile_id=1").fetchone()
    assert shareholders[0] == 18
    assert shareholders[1] == 4000
    assert board == 7  # six attendees; chairperson and managing director are separate roles
    assert {"CHAIRPERSON", "MANAGING_DIRECTOR", "BOARD_MEMBER"} <= roles
    assert status == {"PENDING_VERIFICATION"}
    assert company[1] == "188566"
    assert company[2] == "PENDING_VERIFICATION"
