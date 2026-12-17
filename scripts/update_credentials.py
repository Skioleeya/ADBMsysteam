from __future__ import annotations

import argparse
import json
import sys

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description="Hot-update Longbridge credentials on running v2 service")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Server base URL")
    parser.add_argument("--username", default=None, help="Admin username if auth is enabled")
    parser.add_argument("--password", default=None, help="Admin password if auth is enabled")
    parser.add_argument("--cookie", default=None, help="New Longbridge Cookie header")
    parser.add_argument("--authorization", default=None, help="New Authorization/JWT header")
    parser.add_argument("--extra-json", default=None, help="Extra headers as JSON dict")
    parser.add_argument("--replace", action="store_true", help="Replace all existing headers")
    args = parser.parse_args()

    headers: dict[str, str] = {}
    if args.cookie:
        headers["cookie"] = args.cookie
    if args.authorization:
        headers["authorization"] = args.authorization
    if args.extra_json:
        parsed = json.loads(args.extra_json)
        if not isinstance(parsed, dict):
            raise SystemExit("[ERROR] --extra-json must be a JSON object")
        for k, v in parsed.items():
            headers[str(k)] = str(v)

    if not headers:
        raise SystemExit("[ERROR] Provide at least --cookie, --authorization, or --extra-json")

    with httpx.Client(base_url=args.base_url.rstrip("/"), timeout=15.0) as client:
        if args.username and args.password:
            r_login = client.post(
                "/api/login",
                json={"username": args.username, "password": args.password},
            )
            if r_login.status_code != 200:
                print(f"[ERROR] Login failed ({r_login.status_code}): {r_login.text}", file=sys.stderr)
                return 1

        r_upd = client.post(
            "/api/admin/credentials",
            json={"headers": headers, "replace": args.replace, "skip_probe": False},
        )
        if r_upd.status_code != 200:
            print(f"[ERROR] Hot-update failed ({r_upd.status_code}): {r_upd.text}", file=sys.stderr)
            return 2

        print(f"[OK] Credentials hot-updated: {r_upd.json()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
