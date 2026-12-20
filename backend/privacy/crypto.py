import base64
import hashlib

from cryptography.fernet import Fernet


def derive_fernet_key(secret: str) -> bytes:
    """Return a valid 32-byte URL-safe base64 Fernet key.

    Accepts either an already-encoded Fernet key or an arbitrary non-empty secret
    string (hashed with SHA-256 to 32 bytes).
    """
    if not secret:
        raise ValueError("PII vault encryption secret must not be empty")
    raw = secret.encode("utf-8")
    try:
        decoded = base64.urlsafe_b64decode(raw)
        if len(decoded) == 32 and base64.urlsafe_b64encode(decoded) == raw:
            Fernet(raw)
            return raw
    except Exception:
        pass
    digest = hashlib.sha256(raw).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_pii(plaintext: str, key: bytes) -> bytes:
    """Encrypt plaintext PII using Fernet (AES-128-CBC + HMAC-SHA256)."""
    return Fernet(key).encrypt(plaintext.encode("utf-8"))


def decrypt_pii(token_bytes: bytes, key: bytes) -> str:
    """Decrypt Fernet-encrypted PII bytes back to UTF-8 text."""
    return Fernet(key).decrypt(token_bytes).decode("utf-8")
