from pathlib import Path
import hashlib, json, zipfile

ROOT = Path(__file__).resolve().parents[1]

def test_stage406_source_documents_are_archived_and_classified():
    import pytest
    archive_dir = ROOT / "docs" / "source_archive"
    manifest_path = ROOT / "docs" / "source_archive_manifest.json"
    if not manifest_path.is_file() or not archive_dir.is_dir():
        pytest.skip("الأرشيف الأصلي خاص ومحفوظ محليًا، وليس ضمن حزمة GitHub")
    manifest = json.loads((ROOT / "docs" / "source_archive_manifest.json").read_text(encoding="utf-8"))
    expected = {
        "SRC-MCDR-SHAREHOLDERS-20260609": ("SHAREHOLDERS", "PENDING_RECONCILIATION"),
        "SRC-WA-ASSETS-BOARD-20261206": ("ASSETS", "PENDING_VERIFICATION"),
        "SRC-WA-CORPORATE-CONTRACTS-20261206": ("CONTRACTS_SITES", "PENDING_VERIFICATION"),
    }
    by_code = {item["document_code"]: item for item in manifest}
    for code, (category, status) in expected.items():
        item = by_code[code]
        assert item["category_code"] == category
        assert item["quality_status"] == status
        source = ROOT / "docs" / "source_archive" / item["source_filename"]
        assert source.is_file()
        assert source.stat().st_size == item["source_size_bytes"]
        assert hashlib.sha256(source.read_bytes()).hexdigest() == item["source_sha256"]


def test_stage406_whatsapp_original_archives_are_intact():
    import pytest
    archive_dir = ROOT / "docs" / "source_archive"
    manifest_path = ROOT / "docs" / "source_archive_manifest.json"
    if not manifest_path.is_file() or not archive_dir.is_dir():
        pytest.skip("الأرشيف الأصلي خاص ومحفوظ محليًا، وليس ضمن حزمة GitHub")
    manifest = json.loads((ROOT / "docs" / "source_archive_manifest.json").read_text(encoding="utf-8"))
    by_code = {item["document_code"]: item for item in manifest}
    for code, expected_count in [("SRC-WA-ASSETS-BOARD-20261206", 10), ("SRC-WA-CORPORATE-CONTRACTS-20261206", 17)]:
        item = by_code[code]
        with zipfile.ZipFile(ROOT / "docs" / "source_archive" / item["source_filename"]) as archive:
            assert archive.testzip() is None
            assert len([n for n in archive.namelist() if not n.endswith("/")]) == expected_count


def test_stage406_source_files_are_short_windows_safe_names():
    import pytest
    archive_dir = ROOT / "docs" / "source_archive"
    manifest_path = ROOT / "docs" / "source_archive_manifest.json"
    if not manifest_path.is_file() or not archive_dir.is_dir():
        pytest.skip("الأرشيف الأصلي خاص ومحفوظ محليًا، وليس ضمن حزمة GitHub")
    manifest = json.loads((ROOT / "docs" / "source_archive_manifest.json").read_text(encoding="utf-8"))
    for code in ("SRC-MCDR-SHAREHOLDERS-20260609", "SRC-WA-ASSETS-BOARD-20261206", "SRC-WA-CORPORATE-CONTRACTS-20261206"):
        name = next(x["source_filename"] for x in manifest if x["document_code"] == code)
        assert len(name) < 80
        assert all(ord(ch) < 128 for ch in name)
