import sys
from pathlib import Path
import hashlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db


def test_document_archive_registration_creates_qc_and_module_link(tmp_path):
    path = tmp_path / "documents.sqlite"
    db.initialize(path)
    source = tmp_path / "source.pdf"
    source.write_bytes(b"%PDF-test-document")
    document_id = db.register_archived_document({
        "document_name": "عقد اختبار",
        "document_type": "عقد",
        "file_path": str(source),
        "original_file_path": str(source),
        "category_code": "CONTRACTS_SITES",
        "program_location": "العقود والمواقع",
        "page_count": 1,
    }, user_id=None, path=path)
    rows = db.list_document_quality_register(path=path)
    assert len(rows) == 1
    assert rows[0]["document_id"] == document_id
    assert rows[0]["quality_status"] == "PENDING_REVIEW"
    assert rows[0]["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    with db.get_connection(path) as conn:
        link = conn.execute(
            "SELECT module_code,relation_label FROM archived_document_links WHERE document_id=?",
            (document_id,),
        ).fetchone()
    assert link["module_code"] == "settings"
    assert link["relation_label"] == "العقود والمواقع"


def test_document_qc_status_change_is_audited_and_integrity_checked(tmp_path):
    path = tmp_path / "documents.sqlite"
    db.initialize(path)
    source = tmp_path / "source.pdf"
    source.write_bytes(b"unchanged-original")
    document_id = db.register_archived_document({
        "document_name": "فاتورة اختبار",
        "document_type": "فاتورة",
        "file_path": str(source),
        "original_file_path": str(source),
        "category_code": "ASSETS",
        "program_location": "الأصول الثابتة",
    }, path=path)
    db.update_document_quality_status(document_id, "APPROVED", "تمت مراجعة الملف", None, path)
    assert db.verify_archived_document_integrity(document_id, path)["ok"] is True
    with db.get_connection(path) as conn:
        history = conn.execute(
            "SELECT old_status,new_status,review_notes,reviewer_id FROM document_review_history WHERE document_id=?",
            (document_id,),
        ).fetchall()
    assert [(r["old_status"],r["new_status"]) for r in history] == [
        (None,"PENDING_REVIEW"),("PENDING_REVIEW","APPROVED")
    ]
    assert history[-1]["reviewer_id"] is None


def test_document_integrity_detects_modified_file(tmp_path):
    path = tmp_path / "documents.sqlite"
    db.initialize(path)
    source = tmp_path / "source.pdf"
    source.write_bytes(b"original")
    document_id = db.register_archived_document({
        "document_name": "محضر اختبار",
        "document_type": "محضر",
        "file_path": str(source),
        "original_file_path": str(source),
    }, path=path)
    source.write_bytes(b"changed")
    result = db.verify_archived_document_integrity(document_id, path)
    assert result["ok"] is False
    assert result["status"] == "HASH_MISMATCH"
