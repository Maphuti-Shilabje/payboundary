import os
import uuid
from collections.abc import Generator

import psycopg
import pytest

_PG_PORT = os.environ.get("POSTGRES_PORT", "5432")
TEST_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    f"postgresql://payboundary:payboundary@localhost:{_PG_PORT}/payboundary",
)


@pytest.fixture
def pg_conn() -> Generator[psycopg.Connection, None, None]:
    conn = psycopg.connect(TEST_DATABASE_URL)
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


def insert_test_dispute(
    conn: psycopg.Connection,
    *,
    tenant_id: str = "tenant_logistics_za",
    employee_id: str | None = "EMP-1001",
    message_id: str | None = None,
    redacted_text: str = "synthetic test dispute",
    status: str = "PROCESSING",
    channel: str = "simulator",
) -> str:
    run_id = str(uuid.uuid4())
    msg_id = message_id or f"msg-{run_id}"
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO disputes (
                run_id, tenant_id, channel, message_id, employee_id, redacted_text, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (run_id, tenant_id, channel, msg_id, employee_id, redacted_text, status),
        )
    conn.commit()
    return run_id


def cleanup_test_runs(conn: psycopg.Connection, run_ids: list[str]) -> None:
    if not run_ids:
        return
    with conn.cursor() as cur:
        cur.execute("DELETE FROM pii_vault WHERE run_id = ANY(%s::uuid[])", (run_ids,))
        cur.execute("DELETE FROM mcp_audit_log WHERE run_id = ANY(%s::uuid[])", (run_ids,))
        cur.execute(
            "DELETE FROM consumed_checkpoint_nonces WHERE run_id = ANY(%s::uuid[])", (run_ids,)
        )
        cur.execute("DELETE FROM hitl_approvals WHERE run_id = ANY(%s::uuid[])", (run_ids,))
        cur.execute("DELETE FROM hr_escalations WHERE run_id = ANY(%s::uuid[])", (run_ids,))
        cur.execute("DELETE FROM engine_calculations WHERE run_id = ANY(%s::uuid[])", (run_ids,))
        cur.execute("DELETE FROM payroll_adjustments WHERE run_id = ANY(%s::uuid[])", (run_ids,))
        cur.execute("DELETE FROM idempotency_outbox WHERE run_id = ANY(%s::uuid[])", (run_ids,))
        cur.execute("DELETE FROM webhook_dedup WHERE run_id = ANY(%s::uuid[])", (run_ids,))
        cur.execute("DELETE FROM disputes WHERE run_id = ANY(%s::uuid[])", (run_ids,))
    conn.commit()
