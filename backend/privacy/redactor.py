import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SA_ID_RE = re.compile(r"(?<!\d)(\d{13})(?!\d)")
_BANK_KV_RE = re.compile(
    r"(\bbank_account(?:_id)?\s*[:=]\s*)(\d{4,16})(?!\d)",
    re.IGNORECASE,
)
_BANK_CONTEXT_RE = re.compile(
    r"(\b(?:acct|account|acc|bank)\b[^\d\n]{0,20})(\d{6,16})(?!\d)",
    re.IGNORECASE,
)
_PHONE_INTL_RE = re.compile(r"(?<!\d)(?:\+27|27)[\s-]?[678]\d[\s-]?\d{3}[\s-]?\d{4}(?!\d)")
_PHONE_LOCAL_RE = re.compile(r"(?<!\d)0[678]\d[\s-]?\d{3}[\s-]?\d{4}(?!\d)")
_EXISTING_TOKEN_RE = re.compile(r"^<(?:SA_ID|BANK_ACCT|PHONE|EMAIL|EMP_NAME)_\d+>$")

_SENSITIVE_KEYS: dict[str, str] = {
    "bank_account": "bank_account",
    "bank_account_id": "bank_account",
    "account_number": "bank_account",
    "sa_id": "sa_id",
    "id_number": "sa_id",
    "phone": "phone",
    "msisdn": "phone",
    "wa_id": "phone",
    "email": "email",
    "full_name": "name",
}

_FIELD_PREFIX: dict[str, str] = {
    "sa_id": "SA_ID",
    "bank_account": "BANK_ACCT",
    "phone": "PHONE",
    "email": "EMAIL",
    "name": "EMP_NAME",
}


def _luhn_valid(digits: str) -> bool:
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        d = int(ch)
        if idx % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def is_valid_sa_id(value: str) -> bool:
    """Validate a 13-digit South African ID number (date, citizenship, Luhn)."""
    if len(value) != 13 or not value.isdigit():
        return False
    yy = int(value[0:2])
    mm = int(value[2:4])
    dd = int(value[4:6])
    valid_date = False
    for century in (1900, 2000):
        try:
            date(century + yy, mm, dd)
            valid_date = True
            break
        except ValueError:
            continue
    if not valid_date:
        return False
    if value[10] not in ("0", "1"):
        return False
    return _luhn_valid(value)


@dataclass(frozen=True)
class PIIMatch:
    token: str
    field_type: str
    original_value: str


@dataclass(frozen=True)
class RedactionResult:
    redacted_text: str
    mappings: dict[str, tuple[str, str]] = field(default_factory=dict)

    @property
    def redacted_count(self) -> int:
        return len(self.mappings)


class _TokenRegistry:
    def __init__(self) -> None:
        self._counters: dict[str, int] = {}
        self._by_value: dict[tuple[str, str], str] = {}
        self.mappings: dict[str, tuple[str, str]] = {}

    def register(self, field_type: str, value: str) -> str:
        norm = value.lower() if field_type in ("email", "name") else value
        key = (field_type, norm)
        if key in self._by_value:
            return self._by_value[key]
        idx = self._counters.get(field_type, 0) + 1
        self._counters[field_type] = idx
        token = f"<{_FIELD_PREFIX[field_type]}_{idx}>"
        self._by_value[key] = token
        self.mappings[token] = (field_type, value)
        return token


class PIIRedactor:
    """POPIA-aligned deterministic PII detector and tokenizer.

    Preserves pseudonymous employee IDs (e.g. EMP-1001), monetary amounts,
    dates, and statutory section references.
    """

    def _redact_string(
        self,
        text: str,
        registry: _TokenRegistry,
        known_names: list[str],
    ) -> str:
        if not text:
            return text

        # 1. Emails
        def repl_email(match: re.Match[str]) -> str:
            return registry.register("email", match.group(0))

        text = _EMAIL_RE.sub(repl_email, text)

        # 2. Luhn-validated 13-digit SA IDs
        def repl_sa_id(match: re.Match[str]) -> str:
            candidate = match.group(1)
            if is_valid_sa_id(candidate):
                return registry.register("sa_id", candidate)
            return candidate

        text = _SA_ID_RE.sub(repl_sa_id, text)

        # 3. Context-aware bank account numbers
        def repl_bank(match: re.Match[str]) -> str:
            prefix, acct = match.group(1), match.group(2)
            return f"{prefix}{registry.register('bank_account', acct)}"

        text = _BANK_KV_RE.sub(repl_bank, text)
        text = _BANK_CONTEXT_RE.sub(repl_bank, text)

        # 4. SA phone numbers / MSISDNs
        def repl_phone(match: re.Match[str]) -> str:
            return registry.register("phone", match.group(0))

        text = _PHONE_INTL_RE.sub(repl_phone, text)
        text = _PHONE_LOCAL_RE.sub(repl_phone, text)

        # 5. Known employee names (longest first, word-boundary safe)
        for name in known_names:
            pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.IGNORECASE)

            def repl_name(match: re.Match[str]) -> str:
                return registry.register("name", match.group(0))

            text = pattern.sub(repl_name, text)

        return text

    @staticmethod
    def _prepare_names(known_names: Iterable[str]) -> list[str]:
        cleaned = {n.strip() for n in known_names if n and n.strip()}
        return sorted(cleaned, key=len, reverse=True)

    def redact(self, text: str, *, known_names: Iterable[str] = ()) -> RedactionResult:
        registry = _TokenRegistry()
        names = self._prepare_names(known_names)
        redacted = self._redact_string(text, registry, names)
        return RedactionResult(redacted_text=redacted, mappings=registry.mappings)

    def redact_payload(
        self,
        payload: Any,
        *,
        known_names: Iterable[str] = (),
    ) -> tuple[Any, dict[str, tuple[str, str]]]:
        """Recursively redact strings and sensitive dict fields across a payload."""
        registry = _TokenRegistry()
        names = self._prepare_names(known_names)

        def walk(value: Any, parent_key: str | None = None) -> Any:
            if isinstance(value, dict):
                return {k: walk(v, parent_key=str(k).lower()) for k, v in value.items()}
            if isinstance(value, list):
                return [walk(item, parent_key=parent_key) for item in value]
            if isinstance(value, tuple):
                return tuple(walk(item, parent_key=parent_key) for item in value)
            if isinstance(value, (str, int)) and not isinstance(value, bool):
                if parent_key in _SENSITIVE_KEYS:
                    raw = str(value)
                    if raw and not _EXISTING_TOKEN_RE.match(raw):
                        return registry.register(_SENSITIVE_KEYS[parent_key], raw)
                    return raw
                if isinstance(value, str):
                    return self._redact_string(value, registry, names)
            return value

        return walk(payload), registry.mappings
