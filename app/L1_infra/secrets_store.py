from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.L1_infra.config_loader import ConfigError

PBKDF2_PREFIX = "pbkdf2_sha256"


@dataclass(frozen=True)
class AuthSecrets:
    username: str
    password_hash: str
    session_secret: str
    session_ttl_sec: int


def hash_password(password: str, *, iterations: int = 200_000) -> str:
    """Create a salted PBKDF2-SHA256 password hash string."""
    if not password:
        raise ValueError("Password must not be empty")
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), iterations)
    return f"{PBKDF2_PREFIX}${iterations}${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored pbkdf2_sha256 hash in constant time."""
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != PBKDF2_PREFIX:
        return False
    try:
        iterations = int(parts[1])
    except ValueError:
        return False
    salt = parts[2]
    expected_hex = parts[3]
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), iterations)
    return hmac.compare_digest(digest.hex(), expected_hex)


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.tmp.{os.getpid()}"
    serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    try:
        tmp_path.write_text(serialized, encoding="utf-8")
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass  # Windows ignores POSIX mode bits cleanly
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def load_longbridge_secrets(
    path: Path, *, allowed_headers: tuple[str, ...]
) -> dict[str, str]:
    """
    Load Longbridge auth headers from JSON file.
    Missing file returns {} so server can boot into HALTED and await admin hot-update;
    corrupted file or disallowed keys fail fast with ConfigError.
    """
    if not path.exists():
        return {}
    if not path.is_file():
        raise ConfigError(f"凭证路径非法（非文件）: {path.as_posix()}")
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"凭证文件解析失败 {path.as_posix()}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ConfigError(f"凭证文件根节点必须为 JSON 对象: {path.as_posix()}")

    allowed_set = {h.lower() for h in allowed_headers}
    cleaned: dict[str, str] = {}
    for key, val in parsed.items():
        if not isinstance(key, str) or not isinstance(val, str):
            raise ConfigError(f"凭证文件 {path.as_posix()} 键值必须为 str")
        norm_key = key.strip().lower()
        if norm_key not in allowed_set:
            raise ConfigError(f"凭证文件含未允许的请求头键: {key!r}")
        stripped = val.strip()
        if stripped:
            cleaned[norm_key] = stripped
    return cleaned


def save_longbridge_secrets(
    path: Path,
    headers: dict[str, str],
    *,
    allowed_headers: tuple[str, ...],
) -> dict[str, str]:
    """Validate and atomically persist Longbridge auth headers."""
    allowed_set = {h.lower() for h in allowed_headers}
    cleaned: dict[str, str] = {}
    for key, val in headers.items():
        norm_key = str(key).strip().lower()
        if norm_key not in allowed_set:
            raise ConfigError(f"未允许的请求头键: {key!r}")
        if not isinstance(val, str):
            raise ConfigError(f"请求头 {key!r} 值必须为字符串")
        stripped = val.strip()
        if stripped:
            cleaned[norm_key] = stripped
    if not cleaned:
        raise ConfigError("拒绝保存空凭证集合")
    _atomic_write_json(path, cleaned)
    return cleaned


def load_auth_secrets(path: Path) -> AuthSecrets:
    """Fail-fast loader for server authentication secrets when auth_enabled=true."""
    label = path.as_posix()
    if not path.is_file():
        raise ConfigError(f"鉴权配置缺失: auth_enabled=true 但文件不存在 {label}")
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"鉴权配置解析失败 {label}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ConfigError(f"鉴权配置非法: {label} 根节点必须为 dict")

    username = parsed.get("username")
    password_hash = parsed.get("password_hash")
    session_secret = parsed.get("session_secret")
    ttl = parsed.get("session_ttl_sec")
    if not isinstance(username, str) or not username.strip():
        raise ConfigError(f"鉴权配置非法: {label} username 必须为非空 str")
    if not isinstance(password_hash, str) or not password_hash.startswith(f"{PBKDF2_PREFIX}$"):
        raise ConfigError(f"鉴权配置非法: {label} password_hash 必须为 {PBKDF2_PREFIX}$ 格式")
    if not isinstance(session_secret, str) or len(session_secret.strip()) < 32:
        raise ConfigError(f"鉴权配置非法: {label} session_secret 长度必须 >= 32")
    if isinstance(ttl, bool) or not isinstance(ttl, int) or ttl <= 0:
        raise ConfigError(f"鉴权配置非法: {label} session_ttl_sec 必须为正整数")

    return AuthSecrets(
        username=username.strip(),
        password_hash=password_hash.strip(),
        session_secret=session_secret.strip(),
        session_ttl_sec=ttl,
    )


def save_auth_secrets(path: Path, auth_secrets: AuthSecrets) -> None:
    """Atomically persist AuthSecrets to disk."""
    _atomic_write_json(
        path,
        {
            "username": auth_secrets.username,
            "password_hash": auth_secrets.password_hash,
            "session_secret": auth_secrets.session_secret,
            "session_ttl_sec": auth_secrets.session_ttl_sec,
        },
    )
