import hashlib
import itertools
import os
import random
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gevent import sleep as gevent_sleep
from locust import HttpUser, events, task, constant
from locust import __file__ as _locust_pkg_file
from locust import stats as _locust_stats


class TokenPool:
    def __init__(self):
        self._tokens = []
        self._cycle = None
        self._lock = threading.Lock()

    def load(self, tokens):
        if not tokens:
            raise ValueError("No patient token provided. Set LOCUST_PATIENT_TOKENS or tokens file.")
        self._tokens = tokens
        self._cycle = itertools.cycle(self._tokens)

    def next_token(self):
        if self._cycle is None:
            raise RuntimeError("Token pool is not initialized.")
        with self._lock:
            return next(self._cycle)


TOKEN_POOL = TokenPool()

# 파일별 사전 슬라이싱된 세그먼트 캐시: path.as_posix() → list[bytes]
_FILE_SEGMENTS: dict[str, list[bytes]] = {}


def _patch_stats_entry_max_content_length() -> None:
    if getattr(_locust_stats.StatsEntry, "_max_content_length_patched", False):
        return

    typed_annotations = getattr(_locust_stats.StatsEntryDict, "__annotations__", {})
    if "max_content_length" not in typed_annotations:
        typed_annotations["max_content_length"] = int

    original_init = _locust_stats.StatsEntry.__init__
    original_reset = _locust_stats.StatsEntry.reset
    original_log = _locust_stats.StatsEntry.log
    original_extend = _locust_stats.StatsEntry.extend
    original_to_dict = _locust_stats.StatsEntry.to_dict

    def patched_init(self, stats, name, method, use_response_times_cache=False):
        original_init(self, stats, name, method, use_response_times_cache)
        self.max_content_length = 0

    def patched_reset(self):
        original_reset(self)
        self.max_content_length = 0

    def patched_log(self, response_time, content_length):
        original_log(self, response_time, content_length)
        if content_length is not None:
            self.max_content_length = max(self.max_content_length, int(content_length))

    def patched_extend(self, other):
        original_extend(self, other)
        self.max_content_length = max(
            getattr(self, "max_content_length", 0),
            getattr(other, "max_content_length", 0),
        )

    def patched_to_dict(self, escape_string_values=False):
        result = original_to_dict(self, escape_string_values)
        result["max_content_length"] = getattr(self, "max_content_length", 0)
        return result

    _locust_stats.StatsEntry.__init__ = patched_init
    _locust_stats.StatsEntry.reset = patched_reset
    _locust_stats.StatsEntry.log = patched_log
    _locust_stats.StatsEntry.extend = patched_extend
    _locust_stats.StatsEntry.to_dict = patched_to_dict
    _locust_stats.StatsEntry._max_content_length_patched = True


def _patch_webui_bundle_add_max_size_column() -> None:
    locust_pkg_dir = Path(_locust_pkg_file).resolve().parent
    assets_dir = locust_pkg_dir / "webui" / "dist" / "assets"
    if not assets_dir.exists():
        print(f"[locust] WARNING: Web UI assets directory not found: {assets_dir}")
        return

    patched = False
    for bundle_path in assets_dir.glob("src-*.js"):
        try:
            content = bundle_path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"[locust] WARNING: failed to read Web UI bundle {bundle_path.name}: {exc}")
            continue

        if "maxContentLength" in content:
            return

        updated = content
        replacement_candidates = [
            (
                "{key:`avgContentLength`,title:`Average size (bytes)`,round:2},{key:`currentRps`",
                "{key:`avgContentLength`,title:`Average size (bytes)`,round:2},{key:`maxContentLength`,title:`Max size (bytes)`},{key:`currentRps`",
            ),
            (
                '{key:"avgContentLength",title:"Average size (bytes)",round:2},{key:"currentRps"',
                '{key:"avgContentLength",title:"Average size (bytes)",round:2},{key:"maxContentLength",title:"Max size (bytes)"},{key:"currentRps"',
            ),
        ]
        for old, new in replacement_candidates:
            if old in updated:
                updated = updated.replace(old, new)

        # Fallback for minified variants with different spacing/quoting.
        if updated == content:
            updated = re.sub(
                r"(avgContentLength[\"`],title:[\"`]Average size \(bytes\)[\"`],round:2\}\s*,\s*\{key:[\"`]currentRps)",
                r"avgContentLength`,title:`Average size (bytes)`,round:2},{key:`maxContentLength`,title:`Max size (bytes)`},{key:`currentRps",
                updated,
                count=1,
            )

        if updated != content:
            try:
                bundle_path.write_text(updated, encoding="utf-8")
            except OSError as exc:
                print(f"[locust] WARNING: failed to write patched Web UI bundle {bundle_path.name}: {exc}")
                continue
            print("[locust] patched Web UI bundle with max size column")
            patched = True
            return

    if not patched:
        print("[locust] WARNING: failed to patch Web UI bundle - no matching patterns found")


@events.init.add_listener
def _apply_locust_runtime_patches(environment, **kwargs):
    _patch_stats_entry_max_content_length()
    _patch_webui_bundle_add_max_size_column()


def _read_csv_files(test_data_dir: str) -> list[Path]:
    data_dir = Path(test_data_dir)
    if not data_dir.exists() or not data_dir.is_dir():
        return []
    return sorted(data_dir.glob("*.csv"))


def _load_all_segments(csv_files: list[Path], chunk_rows: int) -> None:
    """CSV 파일을 chunk_rows 행 단위로 슬라이싱해 _FILE_SEGMENTS에 캐시.
    이미 로드된 파일은 재로드하지 않는다.
    """
    for path in csv_files:
        key = path.as_posix()
        if key in _FILE_SEGMENTS:
            continue
        print(f"[locust] slicing {path.name} ...", end=" ", flush=True)
        lines = [l for l in path.read_bytes().split(b"\n") if l.strip()]
        chunks: list[bytes] = []
        for i in range(0, len(lines), chunk_rows):
            chunk = lines[i : i + chunk_rows]
            if len(chunk) < chunk_rows:
                chunk += [b"0.0"] * (chunk_rows - len(chunk))
            chunks.append(b"\n".join(chunk) + b"\n")
        _FILE_SEGMENTS[key] = chunks
        print(f"{len(lines)} rows → {len(chunks)} segments ({chunk_rows} rows/seg)")


def _read_tokens_from_file(path_value: str) -> list[str]:
    path = Path(path_value)
    if not path.exists():
        return []
    tokens = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        tokens.append(stripped)
    return tokens


def _load_tokens(parsed_options) -> list[str]:
    from_env = os.getenv("LOCUST_PATIENT_TOKENS", "").strip()
    env_tokens = [x.strip() for x in from_env.split(",") if x.strip()]

    file_tokens = _read_tokens_from_file(parsed_options.tokens_file)

    tokens = env_tokens + file_tokens
    dedup = list(dict.fromkeys(tokens))
    return dedup


@events.init_command_line_parser.add_listener
def _(parser):
    parser.add_argument(
        "--tokens-file",
        type=str,
        default="patient_tokens.txt",
        env_var="LOCUST_TOKENS_FILE",
        include_in_web_ui=True,
        help="File path with one patient bearer token per line",
    )
    parser.add_argument(
        "--session-fs",
        type=int,
        default=250,
        env_var="LOCUST_SESSION_FS",
        include_in_web_ui=True,
        help="Sampling frequency for session/start",
    )
    parser.add_argument(
        "--signal-duration-sec",
        type=int,
        default=10,
        env_var="LOCUST_SIGNAL_DURATION_SEC",
        include_in_web_ui=True,
        help="duration field for session/send",
    )
    parser.add_argument(
        "--sample-count",
        type=int,
        default=120,
        env_var="LOCUST_SAMPLE_COUNT",
        include_in_web_ui=True,
        help="Row count in generated CSV payload. 120=API 흐름 검증용(기본), 2500=실제 10초 ECG 부하(250Hz×10s), 5000+=대용량 방어 테스트",
    )
    parser.add_argument(
        "--test-data-dir",
        type=str,
        default="./test_data",
        env_var="LOCUST_TEST_DATA_DIR",
        include_in_web_ui=True,
        help="Directory containing CSV files to send as ECG payloads",
    )
    parser.add_argument(
        "--send-interval-ms",
        type=int,
        default=1000,
        env_var="LOCUST_SEND_INTERVAL_MS",
        include_in_web_ui=True,
        help="Interval between session/send requests per virtual phone",
    )
    parser.add_argument(
        "--poll-interval-ms",
        type=int,
        default=2000,
        env_var="LOCUST_POLL_INTERVAL_MS",
        include_in_web_ui=True,
        help="Polling interval for API polling task",
    )
    parser.add_argument(
        "--out-of-order-rate",
        type=float,
        default=0.0,
        env_var="LOCUST_OUT_OF_ORDER_RATE",
        include_in_web_ui=True,
        help="Probability to send future seq first (0.0 ~ 1.0)",
    )
    parser.add_argument(
        "--duplicate-rate",
        type=float,
        default=0.0,
        env_var="LOCUST_DUPLICATE_RATE",
        include_in_web_ui=True,
        help="Probability to resend previous seq (0.0 ~ 1.0)",
    )
    parser.add_argument(
        "--skip-rate",
        type=float,
        default=0.0,
        env_var="LOCUST_SKIP_RATE",
        include_in_web_ui=True,
        help="Probability to skip one seq number (0.0 ~ 1.0)",
    )
    parser.add_argument(
        "--hash-mismatch-rate",
        type=float,
        default=0.0,
        env_var="LOCUST_HASH_MISMATCH_RATE",
        include_in_web_ui=True,
        help="Probability to send a corrupted hash (all zeros). Server returns 400. (0.0 ~ 1.0)",
    )
    parser.add_argument(
        "--send-time-lag-sec",
        type=int,
        default=10,
        env_var="LOCUST_SEND_TIME_LAG_SEC",
        include_in_web_ui=True,
        help="Seconds to subtract from send_time when simulating delayed transmission",
    )
    parser.add_argument(
        "--send-time-lag-rate",
        type=float,
        default=0.0,
        env_var="LOCUST_SEND_TIME_LAG_RATE",
        include_in_web_ui=True,
        help="Probability to apply send_time lag (triggers UNRELIABLE if lag >= 5s). (0.0 ~ 1.0)",
    )
    parser.add_argument(
        "--finish-on-stop",
        type=str,
        default="true",
        env_var="LOCUST_FINISH_ON_STOP",
        include_in_web_ui=True,
        help="Set to 'false' to skip session/finish on stop (simulates app crash / TIMEOUT scenario)",
    )
    


@events.test_start.add_listener
def _(environment, **kwargs):
    options = environment.parsed_options
    configured_host = (getattr(options, "host", "") or "").strip()
    if not configured_host:
        raise RuntimeError(
            "Locust host is empty. Set --host (e.g. https://api.ssafywte.site) or LOCUST_HOST."
        )
    if "localhost" in configured_host or "127.0.0.1" in configured_host:
        raise RuntimeError(
            f"Refusing to run with local host '{configured_host}'. Use real API host, e.g. https://api.ssafywte.site"
        )

    tokens = _load_tokens(options)
    TOKEN_POOL.load(tokens)

    # CSV 파일 로드 & 슬라이싱 (fs × duration_sec 행 단위)
    chunk_rows = max(1, options.session_fs * options.signal_duration_sec)
    csv_files = _read_csv_files(options.test_data_dir)
    if csv_files:
        _load_all_segments(csv_files, chunk_rows)
    else:
        print(f"[locust] WARNING: No CSV files found in '{options.test_data_dir}', will use synthetic ECG")

    num_users = getattr(options, "num_users", None) or getattr(environment, "runner", None) and 0
    print(
        "[locust] loaded tokens="
        f"{len(tokens)}, host={configured_host}, send_interval_ms={options.send_interval_ms}, "
        f"out_of_order_rate={options.out_of_order_rate}, "
        f"duplicate_rate={options.duplicate_rate}, skip_rate={options.skip_rate}, "
        f"hash_mismatch_rate={options.hash_mismatch_rate}, "
        f"send_time_lag_rate={options.send_time_lag_rate}, finish_on_stop={options.finish_on_stop}"
    )
    if num_users and len(tokens) < num_users:
        print(
            f"[locust] WARNING: patient token count ({len(tokens)}) < users ({num_users}). "
            "Tokens will be reused across virtual users — same patient may hold concurrent sessions "
            "causing 409 conflicts. Increase token count or reduce --users."
        )


class MobilePhoneUser(HttpUser):
    host = os.getenv("LOCUST_HOST", "https://api.ssafywte.site")
    wait_time = constant(0)

    def on_start(self):
        self.options = self.environment.parsed_options
        self.token = TOKEN_POOL.next_token()
        self.headers = {
            "Authorization": f"Bearer {self.token}",
        }

        # 파일 순환 (세션마다 다음 파일로)
        file_keys = list(_FILE_SEGMENTS.keys())
        self._file_cycle = itertools.cycle(file_keys) if file_keys else None
        self._segments: list[bytes] = []

        self.session_id = None
        self.next_seq = 0
        self.last_sent_seq = None
        self.max_sent_seq = -1
        self.delayed_seq = []
        self.session_start_at = datetime.now(timezone.utc)

        self._start_session()

    def _start_session(self):
        # 세션마다 다음 파일의 세그먼트로 교체
        if self._file_cycle is not None:
            self._segments = _FILE_SEGMENTS[next(self._file_cycle)]

        with self.client.post(
            "/api/v1/session/start",
            json={"fs": int(self.options.session_fs)},
            headers=self.headers,
            name="session/start",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"start failed: {response.status_code} {response.text}")
                self.session_id = None
                return

            payload = response.json()
            sid = payload.get("session_id")
            if sid is None:
                sid = payload.get("data", {}).get("session_id")

            if sid is None:
                response.failure(f"session_id missing: {response.text}")
                self.session_id = None
                return

            self.session_id = int(sid)
            self.next_seq = 0
            self.last_sent_seq = None
            self.max_sent_seq = -1
            self.delayed_seq = []
            self.session_start_at = datetime.now(timezone.utc)
            response.success()

    def _build_csv(self, seq_no: int) -> tuple[str, bytes]:
        if self._segments:
            # 실제 ECG 데이터: 슬라이싱된 청크 순환
            chunk = self._segments[seq_no % len(self._segments)]
            return (f"seg_{seq_no}.csv", chunk)

        # fallback: 합성 ECG (test_data 없을 때)
        sample_count = max(2, int(self.options.sample_count))
        base = (seq_no % 10) * 0.1
        rows = [f"{base + (i % 7) * 0.01:.6f}" for i in range(sample_count)]
        return (f"{seq_no}.csv", ("\n".join(rows) + "\n").encode("utf-8"))

    def _choose_seq_no(self) -> int:
        if self.last_sent_seq is not None and random.random() < self.options.duplicate_rate:
            return self.last_sent_seq

        if self.delayed_seq and random.random() < 0.5:
            return self.delayed_seq.pop(0)

        seq_no = self.next_seq
        self.next_seq += 1

        if random.random() < self.options.out_of_order_rate:
            self.delayed_seq.append(seq_no)
            seq_no = self.next_seq
            self.next_seq += 1

        if random.random() < self.options.skip_rate:
            self.next_seq += 1

        return seq_no

    @task(4)
    def send_signal(self):
        if self.session_id is None:
            self._start_session()
            gevent_sleep(max(0.001, self.options.send_interval_ms / 1000.0))
            return

        seq_no = self._choose_seq_no()
        duration_sec = max(1, int(self.options.signal_duration_sec))

        start_at = self.session_start_at + timedelta(seconds=seq_no * duration_sec)
        send_time = datetime.now(timezone.utc)
        if random.random() < self.options.send_time_lag_rate:
            send_time -= timedelta(seconds=self.options.send_time_lag_sec)

        csv_filename, csv_bytes = self._build_csv(seq_no)
        hash_hex = hashlib.sha256(csv_bytes).hexdigest()
        if random.random() < self.options.hash_mismatch_rate:
            hash_hex = "0" * 64  # 의도적 변조 → 서버 400 + UNRELIABLE 처리 검증

        data = {
            "session_id": str(self.session_id),
            "seq_no": str(seq_no),
            "start_at": start_at.isoformat(),
            "duration": str(duration_sec),
            "send_time": send_time.isoformat(),
            "fs": str(int(self.options.session_fs)),
            "hash": hash_hex,
        }

        files = {
            "file": (csv_filename, csv_bytes, "text/csv"),
        }

        with self.client.post(
            "/api/v1/session/send",
            data=data,
            files=files,
            headers=self.headers,
            name="session/send",
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                self.last_sent_seq = seq_no
                self.max_sent_seq = max(self.max_sent_seq, seq_no)
                response.success()
            elif response.status_code == 409 and (
                self.options.duplicate_rate > 0 or self.options.out_of_order_rate > 0
            ):
                # 중복 seq 또는 out-of-order로 인한 충돌은 기대 결과
                response.success()
            elif response.status_code == 400 and self.options.hash_mismatch_rate > 0:
                # 의도적 hash mismatch → 서버가 400 반환하는 것이 정상
                response.success()
            else:
                response.failure(f"send failed: {response.status_code} {response.text}")

        gevent_sleep(max(0.001, self.options.send_interval_ms / 1000.0))

    @task(1)
    def poll_auth_me(self):
        self.client.get(
            "/api/v1/auth/me",
            headers=self.headers,
            name="poll/auth-me",
        )
        gevent_sleep(max(0.001, self.options.poll_interval_ms / 1000.0))

    def on_stop(self):
        if self.session_id is None or self.max_sent_seq < 0:
            return

        finish_on_stop = str(self.options.finish_on_stop).lower() not in ("false", "0", "no")
        if not finish_on_stop:
            # --finish-on-stop false: session/finish 미호출 → TIMEOUT 시나리오 재현
            return

        self.client.post(
            "/api/v1/session/finish",
            json={"session_id": self.session_id, "final_seq_no": self.max_sent_seq},
            headers=self.headers,
            name="session/finish",
        )
