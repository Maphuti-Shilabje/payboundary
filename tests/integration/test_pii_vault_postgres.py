import psycopg

from backend.privacy import PIIRedactor, PostgresPIIVaultStore, derive_fernet_key
from tests.integration.conftest import cleanup_test_runs, insert_test_dispute


def test_postgres_pii_vault_encrypts_isolates_and_purges(pg_conn: psycopg.Connection) -> None:
    key = derive_fernet_key("integration-vault-secret")
    vault = PostgresPIIVaultStore(pg_conn, key)
    redactor = PIIRedactor()

    run_id = insert_test_dispute(pg_conn, tenant_id="tenant_logistics_za")
    try:
        result = redactor.redact("ID 9001015009086 email user@example.co.za phone 082 555 1234")
        vault.store("tenant_logistics_za", run_id, result.mappings)

        # Verify encrypted_value never stores plaintext
        with pg_conn.cursor() as cur:
            cur.execute(
                "SELECT vault_token, encrypted_value FROM pii_vault WHERE run_id = %s",
                (run_id,),
            )
            rows = cur.fetchall()
        assert len(rows) == 3
        for _, enc in rows:
            raw_bytes = bytes(enc)
            assert b"9001015009086" not in raw_bytes
            assert b"user@example.co.za" not in raw_bytes
            assert b"082 555 1234" not in raw_bytes

        # Correct tenant + run decrypts
        assert vault.resolve("tenant_logistics_za", run_id, "<SA_ID_1>") == "9001015009086"
        assert vault.resolve("tenant_logistics_za", run_id, "<EMAIL_1>") == "user@example.co.za"

        # Cross-tenant lookup returns None
        assert vault.resolve("tenant_retail_za", run_id, "<SA_ID_1>") is None

        # Purge removes all rows for the run
        assert vault.purge_run("tenant_logistics_za", run_id) == 3
        assert vault.resolve("tenant_logistics_za", run_id, "<SA_ID_1>") is None
    finally:
        cleanup_test_runs(pg_conn, [run_id])
