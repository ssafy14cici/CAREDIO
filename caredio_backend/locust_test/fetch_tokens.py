"""
Keycloak 토큰 발급 스크립트
test1/rkskekfk1 ~ test9/rkskekfk9 계정의 access_token을 가져와
patient_tokens.txt 에 저장합니다.

사용법:
    python fetch_tokens.py
    python fetch_tokens.py --count 5          # test1~test5만
    python fetch_tokens.py --start-index 6 --count 5  # test6~test10
    python fetch_tokens.py --out my_tokens.txt
"""

import argparse
import sys
import urllib.parse
import urllib.request

TOKEN_URL = "https://auth.ssafywte.site/realms/oceansbio/protocol/openid-connect/token"
CLIENT_ID = "oceansbio-android"


def fetch_token(username: str, password: str) -> str:
    payload = urllib.parse.urlencode(
        {
            "grant_type": "password",
            "client_id": CLIENT_ID,
            "username": username,
            "password": password,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        TOKEN_URL,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            import json
            body = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} for {username}: {error_body}") from e

    token = body.get("access_token")
    if not token:
        raise RuntimeError(f"access_token missing in response for {username}: {body}")
    return token


def main():
    parser = argparse.ArgumentParser(description="Fetch patient tokens from Keycloak")
    parser.add_argument(
        "--count",
        type=int,
        default=9,
        help="Number of test accounts to fetch (default: 9)",
    )
    parser.add_argument(
        "--start-index",
        type=int,
        default=1,
        help="First test account index to fetch (default: 1)",
    )
    parser.add_argument(
        "--out",
        type=str,
        default="patient_tokens.txt",
        help="Output file path (default: patient_tokens.txt)",
    )
    args = parser.parse_args()

    tokens = []
    failed = []

    if args.start_index < 1:
        print("--start-index must be >= 1", file=sys.stderr)
        sys.exit(2)
    if args.count < 1:
        print("--count must be >= 1", file=sys.stderr)
        sys.exit(2)

    end_index = args.start_index + args.count - 1
    for progress, i in enumerate(range(args.start_index, end_index + 1), start=1):
        username = f"test{i}"
        # 비밀번호 규칙: rkskekfk + 숫자 (test1→rkskekfk1, test9→rkskekfk9)
        password = f"rkskekfk{i}"
        print(f"[{progress}/{args.count}] Fetching token for {username} ...", end=" ", flush=True)
        try:
            token = fetch_token(username, password)
            tokens.append(token)
            print("OK")
        except RuntimeError as e:
            print(f"FAILED: {e}")
            failed.append(username)

    if not tokens:
        print("No tokens fetched. Exiting without writing file.", file=sys.stderr)
        sys.exit(1)

    with open(args.out, "w", encoding="utf-8") as f:
        for token in tokens:
            f.write(token + "\n")

    print(f"\nWrote {len(tokens)} token(s) to '{args.out}'")
    if failed:
        print(f"Failed accounts: {', '.join(failed)}")


if __name__ == "__main__":
    main()
