from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEST_DIR = ROOT / "tests"
SHARD_COUNT = 4
FILES_PER_BATCH = 5


def main() -> int:
    files = sorted(TEST_DIR.glob("test*.py"))
    if not files:
        print("ERROR: No test files were found.", flush=True)
        return 2

    shards = [files[index::SHARD_COUNT] for index in range(SHARD_COUNT)]
    shards = [shard for shard in shards if shard]
    child_env = os.environ.copy()
    src_path = str(ROOT / "src")
    child_env["PYTHONPATH"] = src_path + (os.pathsep + child_env["PYTHONPATH"] if child_env.get("PYTHONPATH") else "")

    print(
        f"OARSAIL PLATINUM 2026: {len(files)} test files; "
        f"running {len(shards)} isolated shards sequentially, in batches of {FILES_PER_BATCH} files.",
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
                *[str(path.relative_to(ROOT)) for path in batch],
            ]
            print(
                f"\n========== SHARD {shard_index}/{len(shards)} "
                f"BATCH {batch_number} ({len(batch)} files) ==========",
                flush=True,
            )
            started = time.monotonic()
            # Use a temporary log file instead of a pipe: test helpers may spawn
            # child processes which inherit stdout/stderr and keep a pipe open.
            with tempfile.TemporaryFile(mode="w+b") as log_file:
                process = subprocess.Popen(command, cwd=ROOT, env=child_env, stdout=log_file, stderr=subprocess.STDOUT)
                return_code = process.wait()
                log_file.seek(0)
                output = log_file.read().decode("utf-8", errors="replace")
            if output:
                print(output, end="" if output.endswith("\n") else "\n", flush=True)
            elapsed = time.monotonic() - started
            print(f"BATCH {batch_number} EXIT={return_code} ELAPSED={elapsed:.1f}s", flush=True)
            if return_code != 0:
                failed = True
    if failed:
        print("ERROR: One or more isolated test batches failed.", flush=True)
        return 1
    print(f"SUCCESS: All {batch_number} test batches passed.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
