import argparse
import json
import statistics
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from packages.core.hash_util import compute_sha256_from_file


def _iter_files(root: Path, patterns: list[str]) -> list[Path]:
    files: list[Path] = []
    for pattern in patterns:
        files.extend(path for path in root.rglob(pattern) if path.is_file())
    return sorted(set(files))


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure SHA-256 file hashing throughput.")
    parser.add_argument("--root", default="storage", help="Root directory to scan.")
    parser.add_argument("--pattern", action="append", default=["*.csv", "*.npy"], help="Glob pattern. Can be repeated.")
    parser.add_argument("--limit", type=int, default=1000, help="Maximum number of files to hash.")
    args = parser.parse_args()

    files = _iter_files(Path(args.root), args.pattern)[: args.limit]
    durations_ms: list[float] = []
    total_bytes = 0
    started = time.perf_counter()

    for file_path in files:
        file_size = file_path.stat().st_size
        file_started = time.perf_counter()
        compute_sha256_from_file(file_path)
        durations_ms.append((time.perf_counter() - file_started) * 1000)
        total_bytes += file_size

    elapsed_sec = time.perf_counter() - started
    result = {
        "file_count": len(files),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / 1024 / 1024, 3),
        "elapsed_ms": round(elapsed_sec * 1000, 2),
        "throughput_mb_s": round((total_bytes / 1024 / 1024) / elapsed_sec, 2) if elapsed_sec else 0,
        "avg_file_ms": round(statistics.mean(durations_ms), 2) if durations_ms else 0,
        "p95_file_ms": round(sorted(durations_ms)[int(len(durations_ms) * 0.95) - 1], 2) if durations_ms else 0,
        "root": str(Path(args.root)),
        "patterns": args.pattern,
    }
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
