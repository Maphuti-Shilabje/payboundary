from cryptography.fernet import Fernet

from backend.privacy import (
    InMemoryPIIVaultStore,
    PIIRedactor,
    decrypt_pii,
    derive_fernet_key,
    encrypt_pii,
    is_valid_sa_id,
)


def test_sa_id_luhn_validation() -> None:
    # Synthetic valid Luhn SA ID: 9001015009086
    assert is_valid_sa_id("9001015009086") is True
    # Bad check digit
    assert is_valid_sa_id("9001015009087") is False
    # Invalid month (13)
    assert is_valid_sa_id("9013015009086") is False
    # Invalid citizenship digit (2)
    assert is_valid_sa_id("9001015009285") is False
    # Wrong length / non-digit
    assert is_valid_sa_id("900101500908") is False
    assert is_valid_sa_id("900101500908A") is False


def test_redactor_masks_popia_fields_and_preserves_domain_ids() -> None:
    redactor = PIIRedactor()
    text = (
        "Hi, I am Thabo Mokoena (ID 9001015009086), phone +27 82 555 1234 or 071-444-9876. "
        "Email thabo.mokoena@example.co.za. Pay EMP-1001 R22,466.74 on 2026-11-14 per BCEA s6(3) "
        "into bank_account_id=9942001122 or acct: 62123456789. Repeat ID 9001015009086."
    )
    res = redactor.redact(text, known_names=["Thabo Mokoena"])

    # Raw PII must never remain
    for secret in (
        "9001015009086",
        "+27 82 555 1234",
        "071-444-9876",
        "thabo.mokoena@example.co.za",
        "9942001122",
        "62123456789",
        "Thabo Mokoena",
    ):
        assert secret not in res.redacted_text

    # Domain identifiers and statutory refs must survive
    for keep in ("EMP-1001", "R22,466.74", "2026-11-14", "BCEA s6(3)"):
        assert keep in res.redacted_text

    # Repeated ID reuses same token
    assert res.redacted_text.count("<SA_ID_1>") == 2
    assert "<EMAIL_1>" in res.redacted_text
    assert "<PHONE_1>" in res.redacted_text
    assert "<PHONE_2>" in res.redacted_text
    assert "<BANK_ACCT_1>" in res.redacted_text
    assert "<BANK_ACCT_2>" in res.redacted_text
    assert "<EMP_NAME_1>" in res.redacted_text
    assert res.redacted_count == 7


def test_redactor_leaves_invalid_13_digit_number_untouched() -> None:
    redactor = PIIRedactor()
    res = redactor.redact("Ref 1234567890123 for EMP-1002")
    assert "1234567890123" in res.redacted_text
    assert res.redacted_count == 0


def test_redact_payload_scrubs_nested_dicts_and_sensitive_keys() -> None:
    redactor = PIIRedactor()
    payload = {
        "employee_id": "EMP-1001",
        "bank_account_id": "9942",
        "sa_id": "9001015009086",
        "notes": ["Call 082 111 2222", {"email": "hr@example.co.za"}],
    }
    scrubbed, mappings = redactor.redact_payload(payload)
    assert scrubbed["employee_id"] == "EMP-1001"
    assert scrubbed["bank_account_id"] == "<BANK_ACCT_1>"
    assert scrubbed["sa_id"] == "<SA_ID_1>"
    assert scrubbed["notes"][0] == "Call <PHONE_1>"
    assert scrubbed["notes"][1]["email"] == "<EMAIL_1>"
    assert mappings["<BANK_ACCT_1>"] == ("bank_account", "9942")


def test_crypto_roundtrip_accepts_fernet_or_secret() -> None:
    raw_fernet = Fernet.generate_key().decode("ascii")
    key1 = derive_fernet_key(raw_fernet)
    assert key1 == raw_fernet.encode("ascii")

    key2 = derive_fernet_key("local-dev-secret-passphrase")
    ct = encrypt_pii("9001015009086", key2)
    assert b"9001015009086" not in ct
    assert decrypt_pii(ct, key2) == "9001015009086"


def test_in_memory_vault_tenant_isolation_and_purge() -> None:
    key = derive_fernet_key("unit-test-secret")
    vault = InMemoryPIIVaultStore(key)
    vault.store("tenant_logistics_za", "run-1", {"<SA_ID_1>": ("sa_id", "9001015009086")})

    assert vault.resolve("tenant_logistics_za", "run-1", "<SA_ID_1>") == "9001015009086"
    assert vault.resolve("tenant_retail_za", "run-1", "<SA_ID_1>") is None
    assert vault.resolve("tenant_logistics_za", "run-2", "<SA_ID_1>") is None
    assert vault.purge_run("tenant_logistics_za", "run-1") == 1
    assert vault.resolve("tenant_logistics_za", "run-1", "<SA_ID_1>") is None
