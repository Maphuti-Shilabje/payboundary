import base64
import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass
from decimal import Decimal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

DEFAULT_CHECKPOINT_TTL_SECONDS = 300


class InvalidCheckpointTokenError(Exception):
    """Raised when an Ed25519 HITL checkpoint token fails verification."""


class InvalidCallerTokenError(Exception):
    """Raised when a signed tenant-scoped MCP caller token fails verification."""


@dataclass(frozen=True)
class CheckpointClaims:
    jti: str
    run_id: str
    tenant_id: str
    employee_id: str
    payslip_id: str
    engine_calc_id: str
    adjustment_delta: str
    erp_record_version: int
    manager_id: str
    iat: int
    exp: int


@dataclass(frozen=True)
class CallerContext:
    tenant_id: str
    run_id: str
    role: str
    provenance_flags: tuple[str, ...]


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def generate_ed25519_keypair() -> tuple[str, str]:
    """Generate a base64url-encoded raw Ed25519 (private_key, public_key) pair."""
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    priv_raw = priv.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_raw = pub.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return _b64u_encode(priv_raw), _b64u_encode(pub_raw)


def load_private_key(encoded: str) -> Ed25519PrivateKey:
    raw = encoded.strip()
    if raw.startswith("-----BEGIN"):
        key = serialization.load_pem_private_key(raw.encode("utf-8"), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("Expected an Ed25519 private key")
        return key
    return Ed25519PrivateKey.from_private_bytes(_b64u_decode(raw))


def load_public_key(encoded: str) -> Ed25519PublicKey:
    raw = encoded.strip()
    if raw.startswith("-----BEGIN"):
        key = serialization.load_pem_public_key(raw.encode("utf-8"))
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("Expected an Ed25519 public key")
        return key
    return Ed25519PublicKey.from_public_bytes(_b64u_decode(raw))


def mint_checkpoint_token(
    private_key: Ed25519PrivateKey,
    *,
    run_id: str,
    tenant_id: str,
    employee_id: str,
    payslip_id: str,
    engine_calc_id: str,
    adjustment_delta: Decimal | str,
    erp_record_version: int,
    manager_id: str,
    ttl_seconds: int = DEFAULT_CHECKPOINT_TTL_SECONDS,
    jti: str | None = None,
    now: int | None = None,
) -> str:
    iat = int(time.time()) if now is None else int(now)
    payload = {
        "jti": jti or f"chk-{uuid.uuid4().hex}",
        "run_id": run_id,
        "tenant_id": tenant_id,
        "employee_id": employee_id,
        "payslip_id": payslip_id,
        "engine_calc_id": engine_calc_id,
        "adjustment_delta": f"{Decimal(str(adjustment_delta)).quantize(Decimal('0.01'))}",
        "erp_record_version": int(erp_record_version),
        "manager_id": manager_id,
        "iat": iat,
        "exp": iat + ttl_seconds,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = private_key.sign(payload_bytes)
    return f"{_b64u_encode(payload_bytes)}.{_b64u_encode(sig)}"


def verify_checkpoint_token(
    public_key: Ed25519PublicKey,
    token: str,
    *,
    expected_run_id: str | None = None,
    expected_tenant_id: str | None = None,
    expected_employee_id: str | None = None,
    expected_payslip_id: str | None = None,
    expected_engine_calc_id: str | None = None,
    expected_adjustment_delta: Decimal | str | None = None,
    expected_erp_record_version: int | None = None,
    now: int | None = None,
) -> CheckpointClaims:
    if not token or "." not in token:
        raise InvalidCheckpointTokenError("Malformed checkpoint token")
    parts = token.split(".")
    if len(parts) != 2:
        raise InvalidCheckpointTokenError("Malformed checkpoint token")

    try:
        payload_bytes = _b64u_decode(parts[0])
        sig = _b64u_decode(parts[1])
        public_key.verify(sig, payload_bytes)
        data = json.loads(payload_bytes.decode("utf-8"))
    except (InvalidSignature, ValueError, json.JSONDecodeError) as exc:
        raise InvalidCheckpointTokenError("Checkpoint token signature invalid") from exc

    required = (
        "jti",
        "run_id",
        "tenant_id",
        "employee_id",
        "payslip_id",
        "engine_calc_id",
        "adjustment_delta",
        "erp_record_version",
        "manager_id",
        "iat",
        "exp",
    )
    if not all(k in data for k in required):
        raise InvalidCheckpointTokenError("Checkpoint token missing required claims")

    current_ts = int(time.time()) if now is None else int(now)
    if int(data["exp"]) <= current_ts:
        raise InvalidCheckpointTokenError("Checkpoint token expired")
    if int(data["iat"]) > current_ts + 30:
        raise InvalidCheckpointTokenError("Checkpoint token issued in the future")

    checks = [
        (expected_run_id, data["run_id"], "run_id"),
        (expected_tenant_id, data["tenant_id"], "tenant_id"),
        (expected_employee_id, data["employee_id"], "employee_id"),
        (expected_payslip_id, data["payslip_id"], "payslip_id"),
        (expected_engine_calc_id, data["engine_calc_id"], "engine_calc_id"),
        (expected_erp_record_version, int(data["erp_record_version"]), "erp_record_version"),
    ]
    for expected, actual, field in checks:
        if expected is not None and actual != expected:
            raise InvalidCheckpointTokenError(f"Checkpoint token {field} mismatch")

    if expected_adjustment_delta is not None:
        if Decimal(str(data["adjustment_delta"])) != Decimal(str(expected_adjustment_delta)):
            raise InvalidCheckpointTokenError("Checkpoint token adjustment_delta mismatch")

    return CheckpointClaims(
        jti=str(data["jti"]),
        run_id=str(data["run_id"]),
        tenant_id=str(data["tenant_id"]),
        employee_id=str(data["employee_id"]),
        payslip_id=str(data["payslip_id"]),
        engine_calc_id=str(data["engine_calc_id"]),
        adjustment_delta=str(data["adjustment_delta"]),
        erp_record_version=int(data["erp_record_version"]),
        manager_id=str(data["manager_id"]),
        iat=int(data["iat"]),
        exp=int(data["exp"]),
    )


def mint_caller_token(
    secret: str,
    *,
    tenant_id: str,
    run_id: str,
    role: str = "orchestrator",
    provenance_flags: tuple[str, ...] = ("untrusted_external",),
    ttl_seconds: int = 3600,
    now: int | None = None,
) -> str:
    if not secret:
        raise ValueError("MCP caller token secret must not be empty")
    iat = int(time.time()) if now is None else int(now)
    payload = {
        "tenant_id": tenant_id,
        "run_id": run_id,
        "role": role,
        "provenance_flags": list(provenance_flags),
        "iat": iat,
        "exp": iat + ttl_seconds,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).digest()
    return f"{_b64u_encode(payload_bytes)}.{_b64u_encode(sig)}"


def verify_caller_token(
    secret: str,
    token: str,
    *,
    now: int | None = None,
) -> CallerContext:
    if not secret or not token or "." not in token:
        raise InvalidCallerTokenError("Missing or malformed caller token")
    parts = token.split(".")
    if len(parts) != 2:
        raise InvalidCallerTokenError("Malformed caller token")
    try:
        payload_bytes = _b64u_decode(parts[0])
        provided_sig = _b64u_decode(parts[1])
    except ValueError as exc:
        raise InvalidCallerTokenError("Invalid caller token encoding") from exc

    expected_sig = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).digest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise InvalidCallerTokenError("Caller token signature invalid")

    try:
        data = json.loads(payload_bytes.decode("utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise InvalidCallerTokenError("Caller token JSON invalid") from exc

    current_ts = int(time.time()) if now is None else int(now)
    if int(data.get("exp", 0)) <= current_ts:
        raise InvalidCallerTokenError("Caller token expired")

    tenant_id = str(data.get("tenant_id") or "")
    run_id = str(data.get("run_id") or "")
    if not tenant_id or not run_id:
        raise InvalidCallerTokenError("Caller token missing tenant_id or run_id")

    return CallerContext(
        tenant_id=tenant_id,
        run_id=run_id,
        role=str(data.get("role") or "orchestrator"),
        provenance_flags=tuple(str(f) for f in data.get("provenance_flags") or ()),
    )
