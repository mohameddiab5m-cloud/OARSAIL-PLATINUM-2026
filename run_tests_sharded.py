from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEST_DIR = ROOT / "tests"
SHARD_COUNT = 4
FILES_PER_BATCH = 5
BATCH_TIMEOUT_SECONDS = int(os.environ.get("OARSAIL_TEST_BATCH_TIMEOUT_SECONDS", "900"))


def stop_process_tree(process: subprocess.Popen) -> None:
    """Stop pytest and any child processes without leaving Windows workers behind."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main() -> int:
    if BATCH_TIMEOUT_SECONDS <= 0:
        print("ERROR: OARSAIL_TEST_BATCH_TIMEOUT_SECONDS must be positive.", flush=True)
        return 2

    files = sorted(TEST_DIR.glob("test*.py"))
    if not files:
        print("ERROR: No test files were found.", flush=True)
        return 2

    shards = [files[index::SHARD_COUNT] for index in range(SHARD_COUNT)]
    shards = [shard for shard in shards if shard]
    child_env = os.environ.copy()
    src_path = str(ROOT / "src")
    child_env["PYTHONPATH"] = src_path + (os.pathsep + child_env["PYTHONPATH"] if child_env.get("PYTHONPATH") else "")

    total_batches = sum((len(shard) + FILES_PER_BATCH - 1) // FILES_PER_BATCH for shard in shards)
    print(
        f"OARSAIL PLATINUM 2026: {len(files)} test files; "
        f"{total_batches} isolated batches across {len(shards)} sequential shards. "
        f"Per-batch timeout: {BATCH_TIMEOUT_SECONDS}s.",
        flush=True,
    )

    failed = False
    batch_number = 0
    for shard_index, shard in enumerate(shards, start=1):
        for offset in range(0, len(shard), FILES_PER_BATCH):
            batch = shard[offset:offset + FILES_PER_BATCH]
            batch_number += 1
            command = [
                sys.executable,
                "-m",
                "pytest",
                "-vv",
                "-ra",
                *[str(path.relative_to(ROOT)) for path in batch],
            ]
            print(
                f"\n========== SHARD {shard_index}/{len(shards)} "
                f"BATCH {batch_number}/{total_batches} ({len(batch)} files) ==========" ,
                flush=True,
            )
            print("Files: " + ", ".join(path.name for path in batch), flush=True)
            started = time.monotonic()
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
            process = subprocess.Popen(command, cwd=ROOT, env=child_env, creationflags=creationflags)
            try:
                return_code = process.wait(timeout=BATCH_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                elapsed = time.monotonic() - started
                print(
                    f"ERROR: Batch {batch_number}/{total_batches} exceeded "
                    f"{BATCH_TIMEOUT_SECONDS}s after {elapsed:.1f}s. Stopping its process tree.",
                    flush=True,
                )
                stop_process_tree(process)
                return 124
            except KeyboardInterrupt:
                print(
                    f"ERROR: Build was interrupted during batch {batch_number}/{total_batches}. "
                    "Stopping its process tree; this is not a passing test result.",
                    flush=True,
                )
                stop_process_tree(process)
                return 130

            elapsed = time.monotonic() - started
            print(f"BATCH {batch_number}/{total_batches} EXIT={return_code} ELAPSED={elapsed:.1f}s", flush=True)
            if return_code != 0:
                failed = True
                print(f"ERROR: Batch {batch_number}/{total_batches} failed.", flush=True)

    if failed:
        print("ERROR: One or more isolated test batches failed.", flush=True)
        return 1
    print(f"SUCCESS: All {batch_number} test batches passed.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
