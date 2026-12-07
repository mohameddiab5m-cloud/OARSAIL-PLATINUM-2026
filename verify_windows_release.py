from __future__ import annotations

import hashlib
import sqlite3
import struct
import sys
import zipfile
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED_SEED_COUNTS = {
    "customers": 274,
    "captains": 19,
    "boats": 18,
    "accounts": 36,
    "subscription_plans": 4,
}


def pe_machine(path: Path) -> int | None:
    """Return the PE machine code, or None for an invalid/non-PE file."""
    try:
        with path.open("rb") as stream:
            if stream.read(2) != b"MZ":
                return False
            stream.seek(0x3C)
            raw_offset = stream.read(4)
            if len(raw_offset) != 4:
                return False
            pe_offset = struct.unpack("<I", raw_offset)[0]
            if pe_offset < 64:
                return False
            stream.seek(pe_offset)
            if stream.read(4) != b"PE\0\0":
                return False
            machine = stream.read(2)
            return struct.unpack("<H", machine)[0] if len(machine) == 2 else None
    except (OSError, struct.error):
        return None


def is_64bit_windows_pe(path: Path) -> bool:
    return pe_machine(path) == 0x8664


def is_valid_windows_pe(path: Path) -> bool:
    # Inno Setup commonly emits a 32-bit bootstrapper even for x64 install mode.
    return pe_machine(path) in (0x014C, 0x8664)


def find_bundled_seed(app_dir: Path) -> Path | None:
    candidates = (
        app_dir / "_internal" / "seed" / "OarSailPro.sqlite",
        app_dir / "seed" / "OarSailPro.sqlite",
    )
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def verify_seed(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as conn:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                errors.append(f"Seed integrity_check failed: {integrity!r}")
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            for table, expected in EXPECTED_SEED_COUNTS.items():
                if table not in tables:
                    errors.append(f"Seed table is missing: {table}")
                    continue
                actual = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                if actual != expected:
                    errors.append(f"Seed {table}: expected {expected}, found {actual}")
    except (OSError, sqlite3.Error) as exc:
        errors.append(f"Cannot read bundled seed: {exc}")
    return errors


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_release(
    root: Path = ROOT,
    setup_override: Path | None = None,
    app_zip_override: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    app_dir = root / "dist" / "OarSailPro"
    app_exe = app_dir / "OarSailPro.exe"
    setup_exe = (setup_override if setup_override is not None else root / "release" / "OARSAIL_PLATINUM_2026_Setup.exe")
    setup_label = "OARSAIL_PLATINUM_2026_Setup.exe"
    app_zip = root / "release" / "OarSailPro_Windows_x64.zip"
    if app_zip_override is not None:
        app_zip = app_zip_override

    for artifact in (app_exe, setup_exe, app_zip):
        if not artifact.is_file():
            errors.append(f"Release artifact is missing: {artifact.relative_to(root)}")
        elif artifact.stat().st_size < 1024:
            errors.append(f"Release artifact is unexpectedly small: {artifact.relative_to(root)}")
    if app_exe.is_file() and not is_64bit_windows_pe(app_exe):
        errors.append("Application executable is not a valid Windows x64 PE")
    if setup_exe.is_file() and not is_valid_windows_pe(setup_exe):
        errors.append("Inno Setup installer is not a valid Windows PE executable")
    if app_zip.is_file():
        try:
            with zipfile.ZipFile(app_zip) as archive:
                names = set(archive.namelist())
                if not any(name.endswith("OarSailPro.exe") for name in names):
                    errors.append("Portable application ZIP does not contain OarSailPro.exe")
                if archive.testzip() is not None:
                    errors.append("Portable application ZIP failed CRC validation")
        except (OSError, zipfile.BadZipFile) as exc:
            errors.append(f"Portable application ZIP is invalid: {exc}")

    seed = find_bundled_seed(app_dir)
    if seed is None:
        errors.append("Bundled seed/OarSailPro.sqlite is missing from the PyInstaller output")
    else:
        errors.extend(verify_seed(seed))

    if not errors:
        release_dir = root / "release"
        lines = [
            f"{setup_label}  {sha256(setup_exe)}",
            f"OarSailPro.exe  {sha256(app_exe)}",
            f"OarSailPro_Windows_x64.zip  {sha256(app_zip)}",
            f"OarSailPro.sqlite (bundled seed)  {sha256(seed)}",
        ]
        (release_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="ascii")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--setup-path", type=Path, default=None)
    parser.add_argument("--app-zip-path", type=Path, default=None)
    args = parser.parse_args()
    setup_path = ROOT / args.setup_path if args.setup_path and not args.setup_path.is_absolute() else args.setup_path
    app_zip_path = ROOT / args.app_zip_path if args.app_zip_path and not args.app_zip_path.is_absolute() else args.app_zip_path
    errors = verify_release(setup_override=setup_path, app_zip_override=app_zip_path)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print("Release verification FAILED. Do not distribute this installer.", file=sys.stderr)
        return 1
    print("Release verification passed: x64 EXE, app bundle ZIP, Setup PE, and bundled seed validated.")
    print("SHA256SUMS.txt created for installer, application, and seed.")
    print("This does not replace installation and Windows 11 acceptance testing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
