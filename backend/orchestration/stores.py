import json
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol

import psycopg


class DisputeStore(Protocol):
    def create_dispute(
        self,
        *,
        run_id: str,
        tenant_id: str,
        channel: str,
        message_id: str,
        redacted_text: str,
        employee_id: str | None = None,
        status: str = "PROCESSING",
    ) -> None: ...

    def dedup_or_create_webhook(
        self,
        *,
        tenant_id: str,
        message_id: str,
        channel: str,
        redacted_text: str,
    ) -> tuple[bool, str]: ...

    def update_status(
        self,
        run_id: str,
        tenant_id: str,
        status: str,
        *,
        employee_id: str | None = None,
    ) -> None: ...


class HITLStore(Protocol):
    def create_approval(
        self,
        *,
        checkpoint_id: str,
        run_id: str,
        tenant_id: str,
        employee_id: str,
        erp_record_version: int,
        adjustment_delta: Decimal,
        diff_payload: dict[str, Any],
        citations: list[dict[str, Any]],
        ttl_hours: int = 72,
    ) -> dict[str, Any]: ...

    def get_approval(self, checkpoint_id: str, tenant_id: str) -> dict[str, Any] | None: ...

    def list_approvals(
        self, tenant_id: str, *, status: str | None = "PENDING"
    ) -> list[dict[str, Any]]: ...

    def update_decision(
        self,
        checkpoint_id: str,
        tenant_id: str,
        *,
        status: str,
        decision_by: str | None = None,
        decision_reason: str | None = None,
    ) -> bool: ...

    def supersede_sibling_pending(
        self,
        *,
        tenant_id: str,
        employee_id: str,
        erp_record_version: int,
        exclude_checkpoint_id: str,
        decision_by: str | None = None,
    ) -> int: ...


class InMemoryDisputeStore:
    def __init__(self) -> None:
        self.disputes: dict[str, dict[str, Any]] = {}
        self.dedup: dict[tuple[str, str], str] = {}

    def create_dispute(
        self,
        *,
        run_id: str,
        tenant_id: str,
        channel: str,
        message_id: str,
        redacted_text: str,
        employee_id: str | None = None,
        status: str = "PROCESSING",
    ) -> None:
        self.disputes[run_id] = {
            "run_id": run_id,
            "tenant_id": tenant_id,
            "channel": channel,
            "message_id": message_id,
            "redacted_text": redacted_text,
            "employee_id": employee_id,
            "status": status,
        }

    def dedup_or_create_webhook(
        self,
        *,
        tenant_id: str,
        message_id: str,
        channel: str,
        redacted_text: str,
    ) -> tuple[bool, str]:
        key = (tenant_id, message_id)
        if key in self.dedup:
            return False, self.dedup[key]
        run_id = str(uuid.uuid4())
        self.dedup[key] = run_id
        self.create_dispute(
            run_id=run_id,
            tenant_id=tenant_id,
            channel=channel,
            message_id=message_id,
            redacted_text=redacted_text,
        )
        return True, run_id

    def update_status(
        self,
        run_id: str,
        tenant_id: str,
        status: str,
        *,
        employee_id: str | None = None,
    ) -> None:
        row = self.disputes.get(run_id)
        if row and row["tenant_id"] == tenant_id:
            row["status"] = status
            if employee_id is not None:
                row["employee_id"] = employee_id


class InMemoryHITLStore:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    def create_approval(
        self,
        *,
        checkpoint_id: str,
        run_id: str,
        tenant_id: str,
        employee_id: str,
        erp_record_version: int,
        adjustment_delta: Decimal,
        diff_payload: dict[str, Any],
        citations: list[dict[str, Any]],
        ttl_hours: int = 72,
    ) -> dict[str, Any]:
        if checkpoint_id in self.rows:
            return self.rows[checkpoint_id]
        row = {
            "checkpoint_id": checkpoint_id,
            "run_id": run_id,
            "tenant_id": tenant_id,
            "employee_id": employee_id,
            "erp_record_version": erp_record_version,
            "adjustment_delta": f"{Decimal(str(adjustment_delta)):.2f}",
            "diff_payload": diff_payload,
            "citations": citations,
            "status": "PENDING",
            "decision_by": None,
            "decision_reason": None,
            "expires_at": (datetime.now(UTC) + timedelta(hours=ttl_hours)).isoformat(),
        }
        self.rows[checkpoint_id] = row
        return row

    def get_approval(self, checkpoint_id: str, tenant_id: str) -> dict[str, Any] | None:
        row = self.rows.get(checkpoint_id)
        if row and row["tenant_id"] == tenant_id:
            return row
        return None

    def list_approvals(
        self, tenant_id: str, *, status: str | None = "PENDING"
    ) -> list[dict[str, Any]]:
        return [
            r
            for r in self.rows.values()
            if r["tenant_id"] == tenant_id and (status is None or r["status"] == status)
        ]

    def update_decision(
        self,
        checkpoint_id: str,
        tenant_id: str,
        *,
        status: str,
        decision_by: str | None = None,
        decision_reason: str | None = None,
    ) -> bool:
        row = self.get_approval(checkpoint_id, tenant_id)
        if row is None or row["status"] != "PENDING":
            return False
        row["status"] = status
        row["decision_by"] = decision_by
        row["decision_reason"] = decision_reason
        row["decided_at"] = datetime.now(UTC).isoformat()
        return True

    def supersede_sibling_pending(
        self,
        *,
        tenant_id: str,
        employee_id: str,
        erp_record_version: int,
        exclude_checkpoint_id: str,
        decision_by: str | None = None,
    ) -> int:
        count = 0
        now_iso = datetime.now(UTC).isoformat()
        for chk_id, row in self.rows.items():
            if (
                chk_id != exclude_checkpoint_id
                and row["tenant_id"] == tenant_id
                and row["employee_id"] == employee_id
                and int(row["erp_record_version"]) == erp_record_version
                and row["status"] == "PENDING"
            ):
                row["status"] = "STALE_SUPERSEDED"
                if decision_by is not None:
                    row["decision_by"] = decision_by
                row["decision_reason"] = (
                    "Superseded after another adjustment committed to this payslip version"
                )
                row["decided_at"] = now_iso
                count += 1
        return count


class _ConnMixin:
    def __init__(
        self,
        *,
        conn: psycopg.Connection | None = None,
        db_url: str | None = None,
    ) -> None:
        self._conn = conn
        self._db_url = db_url or os.environ.get("DATABASE_URL")

    @contextmanager
    def _connection(self) -> Iterator[psycopg.Connection]:
        if self._conn is not None:
            yield self._conn
            return
        if not self._db_url:
            raise RuntimeError("DATABASE_URL is not configured")
        with psycopg.connect(self._db_url) as conn:
            yield conn


class PostgresDisputeStore(_ConnMixin):
    def create_dispute(
        self,
        *,
        run_id: str,
        tenant_id: str,
        channel: str,
        message_id: str,
        redacted_text: str,
        employee_id: str | None = None,
        status: str = "PROCESSING",
    ) -> None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO disputes (
                        run_id, tenant_id, channel, message_id, employee_id,
                        provenance, redacted_text, status
                    )
                    VALUES (%s, %s, %s, %s, %s, 'untrusted_external', %s, %s)
                    """,
                    (run_id, tenant_id, channel, message_id, employee_id, redacted_text, status),
                )
            conn.commit()

    def dedup_or_create_webhook(
        self,
        *,
        tenant_id: str,
        message_id: str,
        channel: str,
        redacted_text: str,
    ) -> tuple[bool, str]:
        candidate_run_id = str(uuid.uuid4())
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT run_id FROM webhook_dedup WHERE tenant_id = %s AND message_id = %s",
                    (tenant_id, message_id),
                )
                row = cur.fetchone()
                if row is not None:
                    conn.commit()
                    return False, str(row[0])

                cur.execute(
                    """
                    INSERT INTO disputes (
                        run_id, tenant_id, channel, message_id,
                        provenance, redacted_text, status
                    )
                    VALUES (%s, %s, %s, %s, 'untrusted_external', %s, 'PROCESSING')
                    """,
                    (candidate_run_id, tenant_id, channel, message_id, redacted_text),
                )
                cur.execute(
                    """
                    INSERT INTO webhook_dedup (tenant_id, message_id, run_id, channel)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (tenant_id, message_id) DO NOTHING
                    RETURNING run_id
                    """,
                    (tenant_id, message_id, candidate_run_id, channel),
                )
                inserted = cur.fetchone()
                if inserted is None:
                    conn.rollback()
                    cur.execute(
                        "SELECT run_id FROM webhook_dedup "
                        "WHERE tenant_id = %s AND message_id = %s",
                        (tenant_id, message_id),
                    )
                    existing = cur.fetchone()
                    conn.commit()
                    return False, str(existing[0])
            conn.commit()
        return True, candidate_run_id

    def update_status(
        self,
        run_id: str,
        tenant_id: str,
        status: str,
        *,
        employee_id: str | None = None,
    ) -> None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                if employee_id is not None:
                    cur.execute(
                        """
                        UPDATE disputes
                        SET status = %s, employee_id = %s, updated_at = NOW()
                        WHERE run_id = %s AND tenant_id = %s
                        """,
                        (status, employee_id, run_id, tenant_id),
                    )
                else:
                    cur.execute(
                        """
                        UPDATE disputes
                        SET status = %s, updated_at = NOW()
                        WHERE run_id = %s AND tenant_id = %s
                        """,
                        (status, run_id, tenant_id),
                    )
            conn.commit()


def _hitl_row_to_dict(row: tuple[Any, ...]) -> dict[str, Any]:
    diff = row[6] if isinstance(row[6], dict) else json.loads(row[6])
    cits = row[7] if isinstance(row[7], list) else json.loads(row[7])
    return {
        "checkpoint_id": str(row[0]),
        "run_id": str(row[1]),
        "tenant_id": row[2],
        "employee_id": row[3],
        "erp_record_version": int(row[4]),
        "adjustment_delta": f"{Decimal(str(row[5])):.2f}",
        "diff_payload": diff,
        "citations": cits,
        "status": row[8],
        "decision_by": row[9],
        "decision_reason": row[10],
        "expires_at": row[11].isoformat() if row[11] else None,
        "created_at": row[12].isoformat() if row[12] else None,
        "decided_at": row[13].isoformat() if row[13] else None,
        "redacted_text": row[14] if len(row) > 14 else None,
        "channel": row[15] if len(row) > 15 else None,
    }


_HITL_SELECT = """
    SELECT h.checkpoint_id, h.run_id, h.tenant_id, h.employee_id, h.erp_record_version,
           h.adjustment_delta, h.diff_payload, h.citations, h.status, h.decision_by,
           h.decision_reason, h.expires_at, h.created_at, h.decided_at,
           d.redacted_text, d.channel
    FROM hitl_approvals h
    LEFT JOIN disputes d ON d.run_id = h.run_id
"""


class PostgresHITLStore(_ConnMixin):
    def create_approval(
        self,
        *,
        checkpoint_id: str,
        run_id: str,
        tenant_id: str,
        employee_id: str,
        erp_record_version: int,
        adjustment_delta: Decimal,
        diff_payload: dict[str, Any],
        citations: list[dict[str, Any]],
        ttl_hours: int = 72,
    ) -> dict[str, Any]:
        expires_at = datetime.now(UTC) + timedelta(hours=ttl_hours)
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO hitl_approvals (
                        checkpoint_id, run_id, tenant_id, employee_id,
                        erp_record_version, adjustment_delta, diff_payload,
                        citations, status, expires_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, 'PENDING', %s)
                    ON CONFLICT (checkpoint_id) DO NOTHING
                    """,
                    (
                        checkpoint_id,
                        run_id,
                        tenant_id,
                        employee_id,
                        erp_record_version,
                        adjustment_delta,
                        json.dumps(diff_payload, default=str),
                        json.dumps(citations, default=str),
                        expires_at,
                    ),
                )
            conn.commit()
        found = self.get_approval(checkpoint_id, tenant_id)
        assert found is not None
        return found

    def get_approval(self, checkpoint_id: str, tenant_id: str) -> dict[str, Any] | None:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                _HITL_SELECT + " WHERE h.checkpoint_id = %s AND h.tenant_id = %s",
                (checkpoint_id, tenant_id),
            )
            row = cur.fetchone()
        return _hitl_row_to_dict(row) if row else None

    def list_approvals(
        self, tenant_id: str, *, status: str | None = "PENDING"
    ) -> list[dict[str, Any]]:
        with self._connection() as conn, conn.cursor() as cur:
            if status is None:
                cur.execute(
                    _HITL_SELECT + " WHERE h.tenant_id = %s ORDER BY h.created_at DESC",
                    (tenant_id,),
                )
            else:
                cur.execute(
                    _HITL_SELECT
                    + " WHERE h.tenant_id = %s AND h.status = %s ORDER BY h.created_at DESC",
                    (tenant_id, status),
                )
            rows = cur.fetchall()
        return [_hitl_row_to_dict(r) for r in rows]

    def update_decision(
        self,
        checkpoint_id: str,
        tenant_id: str,
        *,
        status: str,
        decision_by: str | None = None,
        decision_reason: str | None = None,
    ) -> bool:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE hitl_approvals
                    SET status = %s,
                        decision_by = COALESCE(%s, decision_by),
                        decision_reason = COALESCE(%s, decision_reason),
                        decided_at = NOW()
                    WHERE checkpoint_id = %s
                      AND tenant_id = %s
                      AND status = 'PENDING'
                    """,
                    (status, decision_by, decision_reason, checkpoint_id, tenant_id),
                )
                updated = (cur.rowcount or 0) == 1
            conn.commit()
        return updated

    def supersede_sibling_pending(
        self,
        *,
        tenant_id: str,
        employee_id: str,
        erp_record_version: int,
        exclude_checkpoint_id: str,
        decision_by: str | None = None,
    ) -> int:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE hitl_approvals
                    SET status = 'STALE_SUPERSEDED',
                        decision_by = COALESCE(%s, decision_by),
                        decision_reason = %s,
                        decided_at = NOW()
                    WHERE tenant_id = %s
                      AND employee_id = %s
                      AND erp_record_version = %s
                      AND checkpoint_id <> %s
                      AND status = 'PENDING'
                    """,
                    (
                        decision_by,
                        "Superseded after another adjustment committed to this payslip version",
                        tenant_id,
                        employee_id,
                        erp_record_version,
                        exclude_checkpoint_id,
                    ),
                )
                count = int(cur.rowcount or 0)
            conn.commit()
        return count
