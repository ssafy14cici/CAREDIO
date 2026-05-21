import argparse
import json
import os
import statistics
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def _request_once(url: str, token: str | None, timeout: float) -> tuple[float, int, int]:
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers)
    started = time.perf_counter()
    with urlopen(request, timeout=timeout) as response:
        body = response.read()
        elapsed_ms = (time.perf_counter() - started) * 1000
        return elapsed_ms, len(body), response.status


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure result polling/detail API latency.")
    parser.add_argument("--url", required=True, help="Full API URL to benchmark.")
    parser.add_argument("--token", default=os.environ.get("BENCHMARK_AUTH_TOKEN"), help="Bearer token. Defaults to BENCHMARK_AUTH_TOKEN.")
    parser.add_argument("--count", type=int, default=30, help="Number of requests.")
    parser.add_argument("--timeout", type=float, default=10.0, help="Request timeout seconds.")
    args = parser.parse_args()

    durations_ms: list[float] = []
    sizes: list[int] = []
    status_codes: list[int] = []

    for _ in range(args.count):
        try:
            elapsed_ms, size, status_code = _request_once(args.url, args.token, args.timeout)
        except HTTPError as ex:
            elapsed_ms = 0
            size = len(ex.read())
            status_code = ex.code
        durations_ms.append(elapsed_ms)
        sizes.append(size)
        status_codes.append(status_code)

    successful_durations = [duration for duration, status_code in zip(durations_ms, status_codes) if 200 <= status_code < 400]
    result = {
        "url": args.url,
        "request_count": args.count,
        "success_count": len(successful_durations),
        "status_codes": sorted(set(status_codes)),
        "avg_ms": round(statistics.mean(successful_durations), 2) if successful_durations else 0,
        "p95_ms": round(sorted(successful_durations)[int(len(successful_durations) * 0.95) - 1], 2) if successful_durations else 0,
        "min_ms": round(min(successful_durations), 2) if successful_durations else 0,
        "max_ms": round(max(successful_durations), 2) if successful_durations else 0,
        "avg_payload_bytes": round(statistics.mean(sizes), 2) if sizes else 0,
    }
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
