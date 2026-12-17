from __future__ import annotations

import argparse
import getpass
import secrets
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.L1_infra.config_loader import load_server_config, load_upstream_config
from app.L1_infra.secrets_store import (
    AuthSecrets,
    hash_password,
    save_auth_secrets,
    save_longbridge_secrets,
)


def init_auth(username: str, password: str | None, ttl_sec: int) -> None:
    server_cfg = load_server_config(PROJECT_ROOT / "config" / "server.yaml")
    auth_path = PROJECT_ROOT / server_cfg.auth_secrets_path
    plain = password if password is not None else getpass.getpass("Admin password: ")
    if not plain:
        raise SystemExit("[ERROR] Password cannot be empty")
    secret_obj = AuthSecrets(
        username=username.strip(),
        password_hash=hash_password(plain),
        session_secret=secrets.token_hex(32),
        session_ttl_sec=ttl_sec,
    )
    save_auth_secrets(auth_path, secret_obj)
    print(f"[OK] Auth secrets written -> {auth_path}")


def init_longbridge(cookie: str | None, authorization: str | None) -> None:
    up_cfg = load_upstream_config(PROJECT_ROOT / "config" / "upstream.yaml")
    lb_path = PROJECT_ROOT / up_cfg.secrets_path
    headers: dict[str, str] = {}
    if cookie:
        headers["cookie"] = cookie.strip()
    if authorization:
        headers["authorization"] = authorization.strip()
    if not headers:
        raise SystemExit("[ERROR] Provide --cookie and/or --authorization")
    save_longbridge_secrets(lb_path, headers, allowed_headers=up_cfg.allowed_auth_headers)
    print(f"[OK] Longbridge secrets written -> {lb_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize v2 auth and Longbridge secret files")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_auth = sub.add_parser("auth", help="Write config/auth.secret.json")
    p_auth.add_argument("--username", default="admin")
    p_auth.add_argument("--password", default=None)
    p_auth.add_argument("--ttl-sec", type=int, default=43200)

    p_lb = sub.add_parser("longbridge", help="Write config/longbridge.secret.json")
    p_lb.add_argument("--cookie", default=None)
    p_lb.add_argument("--authorization", default=None)

    args = parser.parse_args()
    if args.cmd == "auth":
        init_auth(args.username, args.password, args.ttl_sec)
    elif args.cmd == "longbridge":
        init_longbridge(args.cookie, args.authorization)


if __name__ == "__main__":
    main()
