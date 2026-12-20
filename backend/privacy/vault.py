from typing import Protocol

import psycopg

from backend.privacy.crypto import decrypt_pii, encrypt_pii


def _scoped_vault_key(tenant_id: str, run_id: str, token: str) -> str:
    return f"{tenant_id}:{run_id}:{token}"


class PIIVaultStore(Protocol):
    def store(
        self,
        tenant_id: str,
        run_id: str,
        mappings: dict[str, tuple[str, str]],
    ) -> None: ...

    def resolve(self, tenant_id: str, run_id: str, token: str) -> str | None: ...

    def purge_run(self, tenant_id: str, run_id: str) -> int: ...


class InMemoryPIIVaultStore:
    """In-memory encrypted vault for fast isolated unit tests."""

    def __init__(self, key: bytes) -> None:
        self._key = key
        self._rows: dict[str, tuple[str, str, str, bytes]] = {}

    def store(
        self,
        tenant_id: str,
        run_id: str,
        mappings: dict[str, tuple[str, str]],
    ) -> None:
        for token, (field_type, plaintext) in mappings.items():
            db_key = _scoped_vault_key(tenant_id, run_id, token)
            self._rows[db_key] = (
                tenant_id,
                run_id,
                field_type,
                encrypt_pii(plaintext, self._key),
            )

    def resolve(self, tenant_id: str, run_id: str, token: str) -> str | None:
        db_key = _scoped_vault_key(tenant_id, run_id, token)
        row = self._rows.get(db_key)
        if row is None:
            return None
        row_tenant, row_run, _, encrypted = row
        if row_tenant != tenant_id or row_run != run_id:
            return None
        return decrypt_pii(encrypted, self._key)

    def purge_run(self, tenant_id: str, run_id: str) -> int:
        to_delete = [
            k
            for k, (row_tenant, row_run, _, _) in self._rows.items()
            if row_tenant == tenant_id and row_run == run_id
        ]
        for k in to_delete:
            del self._rows[k]
        return len(to_delete)


class PostgresPIIVaultStore:
    """Tenant- and run-scoped encrypted PII vault backed by Postgres."""

    def __init__(self, conn: psycopg.Connection, key: bytes) -> None:
        self._conn = conn
        self._key = key

    def store(
        self,
        tenant_id: str,
        run_id: str,
        mappings: dict[str, tuple[str, str]],
    ) -> None:
        if not mappings:
            return
        with self._conn.cursor() as cur:
            for token, (field_type, plaintext) in mappings.items():
                db_key = _scoped_vault_key(tenant_id, run_id, token)
                encrypted = encrypt_pii(plaintext, self._key)
                cur.execute(
                    """
                    INSERT INTO pii_vault (
                        vault_token, tenant_id, run_id, field_type, encrypted_value, purge_after
                    )
                    VALUES (%s, %s, %s, %s, %s, NOW() + INTERVAL '90 days')
                    ON CONFLICT (vault_token) DO NOTHING
                    """,
                    (db_key, tenant_id, run_id, field_type, encrypted),
                )
        self._conn.commit()

    def resolve(self, tenant_id: str, run_id: str, token: str) -> str | None:
        db_key = _scoped_vault_key(tenant_id, run_id, token)
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT encrypted_value
                FROM pii_vault
                WHERE vault_token = %s AND tenant_id = %s AND run_id = %s
                """,
                (db_key, tenant_id, run_id),
            )
            row = cur.fetchone()
        if row is None:
            return None
        encrypted = bytes(row[0]) if not isinstance(row, dict) else bytes(row["encrypted_value"])
        return decrypt_pii(encrypted, self._key)

    def purge_run(self, tenant_id: str, run_id: str) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "DELETE FROM pii_vault WHERE tenant_id = %s AND run_id = %s",
                (tenant_id, run_id),
            )
            deleted = cur.rowcount or 0
        self._conn.commit()
        return deleted
