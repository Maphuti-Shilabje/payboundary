import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass


class ManagerAuthError(Exception):
    """Raised when a manager bearer token is missing, malformed, or expired."""


@dataclass(frozen=True)
class ManagerContext:
    manager_id: str
    tenant_id: str
    role: str


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(data: str) -> bytes:
    return base64.urlsafe_b64decode((data + "=" * (-len(data) % 4)).encode("ascii"))


def mint_manager_token(
    secret: str,
    *,
    manager_id: str,
    tenant_id: str,
    role: str = "payroll_manager",
    ttl_seconds: int = 3600,
    now: int | None = None,
) -> str:
    if not secret:
        raise ValueError("Manager auth secret must not be empty")
    iat = int(time.time()) if now is None else int(now)
    payload = {
        "manager_id": manager_id,
        "tenant_id": tenant_id,
        "role": role,
        "iat": iat,
        "exp": iat + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).digest()
    return f"{_b64u_encode(raw)}.{_b64u_encode(sig)}"


def verify_manager_token(
    secret: str,
    token: str | None,
    *,
    now: int | None = None,
) -> ManagerContext:
    if not secret or not token or "." not in token:
        raise ManagerAuthError("Missing or malformed manager auth token")
    parts = token.split(".")
    if len(parts) != 2:
        raise ManagerAuthError("Malformed manager auth token")
    try:
        raw = _b64u_decode(parts[0])
        provided_sig = _b64u_decode(parts[1])
    except ValueError as exc:
        raise ManagerAuthError("Invalid manager token encoding") from exc

    expected_sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).digest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise ManagerAuthError("Invalid manager token signature")

    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise ManagerAuthError("Invalid manager token payload") from exc

    current_ts = int(time.time()) if now is None else int(now)
    if int(data.get("exp", 0)) <= current_ts:
        raise ManagerAuthError("Manager token expired")

    manager_id = str(data.get("manager_id") or "")
    tenant_id = str(data.get("tenant_id") or "")
    if not manager_id or not tenant_id:
        raise ManagerAuthError("Manager token missing required claims")
    return ManagerContext(
        manager_id=manager_id,
        tenant_id=tenant_id,
        role=str(data.get("role") or "payroll_manager"),
    )
