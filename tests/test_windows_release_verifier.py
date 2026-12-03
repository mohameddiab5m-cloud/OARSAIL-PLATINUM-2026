from __future__ import annotations

import importlib.util
import sqlite3
import struct
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "verify_windows_release.py"
SPEC = importlib.util.spec_from_file_location("verify_windows_release", MODULE_PATH)
verifier = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(verifier)


def _write_pe(path: Path, machine: int = 0x8664) -> None:
    data = bytearray(256)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 128)
    data[128:132] = b"PE\0\0"
    struct.pack_into("<H", data, 132, machine)
    path.write_bytes(data)


def test_release_verifier_accepts_amd64_pe(tmp_path):
    pe = tmp_path / "app.exe"
    _write_pe(pe)
    assert verifier.is_64bit_windows_pe(pe)


def test_release_verifier_rejects_x86_application_pe(tmp_path):
    pe = tmp_path / "app.exe"
    _write_pe(pe, 0x014C)
    assert not verifier.is_64bit_windows_pe(pe)


def test_release_verifier_accepts_x86_inno_setup_bootstrapper(tmp_path):
    pe = tmp_path / "setup.exe"
    _write_pe(pe, 0x014C)
    assert verifier.is_valid_windows_pe(pe)


def test_release_verifier_rejects_non_pe_file(tmp_path):
    pe = tmp_path / "app.exe"
    pe.write_bytes(b"not an executable")
    assert not verifier.is_64bit_windows_pe(pe)


def test_seed_verifier_checks_integrity_and_expected_counts(tmp_path):
    db = tmp_path / "seed.sqlite"
    with sqlite3.connect(db) as conn:
        for table in verifier.EXPECTED_SEED_COUNTS:
            conn.execute(f'CREATE TABLE "{table}" (id INTEGER)')
            count = verifier.EXPECTED_SEED_COUNTS[table]
            conn.executemany(f'INSERT INTO "{table}" VALUES (?)', [(i,) for i in range(count)])
    assert verifier.verify_seed(db) == []


def test_seed_verifier_detects_wrong_seed_count(tmp_path):
    db = tmp_path / "seed.sqlite"
    with sqlite3.connect(db) as conn:
        for table, count in verifier.EXPECTED_SEED_COUNTS.items():
            conn.execute(f'CREATE TABLE "{table}" (id INTEGER)')
            actual = count - 1 if table == "customers" else count
            conn.executemany(f'INSERT INTO "{table}" VALUES (?)', [(i,) for i in range(actual)])
    errors = verifier.verify_seed(db)
    assert any("customers" in error and "expected 274" in error for error in errors)
