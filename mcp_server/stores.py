import json
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg

from mcp_server.policy import (
    EngineCalculationRecord,
    ERPConflictError,
    ERPNotFoundError,
)
from mock_erp.store import NotFoundError, PostgresERPStore, StaleRecordConflictError


class InMemoryAuditStore:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def append(
        self,
        *,
        run_id: str,
        tenant_id: str,
        tool_name: str,
        decision: str,
        denial_reason: str | None,
        taint_status: str,
        redacted_args: dict[str, Any],
    ) -> int:
        audit_id = len(self.rows) + 1
        self.rows.append(
            {
                "audit_id": audit_id,
                "run_id": run_id,
                "tenant_id": tenant_id,
                "tool_name": tool_name,
                "decision": decision,
                "denial_reason": denial_reason,
                "taint_status": taint_status,
                "redacted_args": redacted_args,
            }
        )
        return audit_id


class InMemoryNonceStore:
    def __init__(self) -> None:
        self.consumed: set[str] = set()

    def consume(
        self,
        *,
        jti: str,
        run_id: str,
        tenant_id: str,
        manager_id: str,
        expires_at: datetime,
    ) -> bool:
        if jti in self.consumed:
            return False
        self.consumed.add(jti)
        return True


class InMemoryEngineCalcStore:
    def __init__(self) -> None:
        self._records: dict[str, EngineCalculationRecord] = {}

    def save(self, record: EngineCalculationRecord) -> None:
        self._records[record.engine_calc_id] = record

    def get(self, engine_calc_id: str) -> EngineCalculationRecord | None:
        return self._records.get(engine_calc_id)


class InMemoryHREscalationStore:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def create(
        self,
        *,
        run_id: str,
        tenant_id: str,
        category: str,
        redacted_summary: str,
    ) -> str:
        esc_id = str(uuid.uuid4())
        self.rows.append(
            {
                "escalation_id": esc_id,
                "run_id": run_id,
                "tenant_id": tenant_id,
                "category": category,
                "redacted_summary": redacted_summary,
            }
        )
        return esc_id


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


class PostgresAuditStore(_ConnMixin):
    """Append-only Postgres audit store (INSERT and SELECT only)."""

    def append(
        self,
        *,
        run_id: str,
        tenant_id: str,
        tool_name: str,
        decision: str,
        denial_reason: str | None,
        taint_status: str,
        redacted_args: dict[str, Any],
    ) -> int:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO mcp_audit_log (
                        run_id, tenant_id, tool_name, decision,
                        denial_reason, taint_status, redacted_args
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                    RETURNING audit_id
                    """,
                    (
                        run_id,
                        tenant_id,
                        tool_name,
                        decision,
                        denial_reason,
                        taint_status,
                        json.dumps(redacted_args, default=str),
                    ),
                )
                audit_id = int(cur.fetchone()[0])
            conn.commit()
        return audit_id


class PostgresNonceStore(_ConnMixin):
    """Single-use Ed25519 checkpoint nonce registry."""

    def consume(
        self,
        *,
        jti: str,
        run_id: str,
        tenant_id: str,
        manager_id: str,
        expires_at: datetime,
    ) -> bool:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO consumed_checkpoint_nonces (
                        jti, run_id, tenant_id, manager_id, expires_at
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (jti) DO NOTHING
                    """,
                    (jti, run_id, tenant_id, manager_id, expires_at),
                )
                inserted = (cur.rowcount or 0) == 1
            conn.commit()
        return inserted


class PostgresEngineCalcStore(_ConnMixin):
    """Stores persisted pure-Python engine calculation bindings."""

    def save(self, record: EngineCalculationRecord) -> None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO engine_calculations (
                        engine_calc_id, run_id, tenant_id, employee_id, payslip_id,
                        erp_record_version, gross_delta, paye_delta, uif_delta,
                        adjustment_delta, requires_hitl, rule_ids, compliance_flags, diff_payload
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (engine_calc_id) DO NOTHING
                    """,
                    (
                        record.engine_calc_id,
                        record.run_id,
                        record.tenant_id,
                        record.employee_id,
                        record.payslip_id,
                        record.erp_record_version,
                        record.gross_delta,
                        record.paye_delta,
                        record.uif_delta,
                        record.adjustment_delta,
                        record.requires_hitl,
                        list(record.rule_ids),
                        list(record.compliance_flags),
                        json.dumps(record.diff_payload, default=str),
                    ),
                )
            conn.commit()

    def get(self, engine_calc_id: str) -> EngineCalculationRecord | None:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT engine_calc_id, run_id, tenant_id, employee_id, payslip_id,
                       erp_record_version, gross_delta, paye_delta, uif_delta,
                       adjustment_delta, requires_hitl, rule_ids, compliance_flags, diff_payload
                FROM engine_calculations
                WHERE engine_calc_id = %s
                """,
                (engine_calc_id,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        diff = row[13] if isinstance(row[13], dict) else json.loads(row[13])
        return EngineCalculationRecord(
            engine_calc_id=row[0],
            run_id=str(row[1]),
            tenant_id=row[2],
            employee_id=row[3],
            payslip_id=row[4],
            erp_record_version=int(row[5]),
            gross_delta=Decimal(str(row[6])),
            paye_delta=Decimal(str(row[7])),
            uif_delta=Decimal(str(row[8])),
            adjustment_delta=Decimal(str(row[9])),
            requires_hitl=bool(row[10]),
            rule_ids=tuple(row[11] or ()),
            compliance_flags=tuple(row[12] or ()),
            diff_payload=diff,
        )


class PostgresHREscalationStore(_ConnMixin):
    def create(
        self,
        *,
        run_id: str,
        tenant_id: str,
        category: str,
        redacted_summary: str,
    ) -> str:
        esc_id = str(uuid.uuid4())
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO hr_escalations (
                        escalation_id, run_id, tenant_id, category, redacted_summary, status
                    )
                    VALUES (%s, %s, %s, %s, %s, 'OPEN')
                    """,
                    (esc_id, run_id, tenant_id, category, redacted_summary),
                )
            conn.commit()
        return esc_id


class DirectERPToolClient:
    """In-process adapter wrapping PostgresERPStore for direct MCP execution."""

    def __init__(self, store: PostgresERPStore) -> None:
        self._store = store

    def get_employee_owner(self, employee_id: str) -> str | None:
        return self._store.get_employee_owner(employee_id)

    def get_payslip(self, tenant_id: str, employee_id: str, pay_period: str) -> dict[str, Any]:
        try:
            return self._store.get_payslip(tenant_id, employee_id, pay_period)
        except NotFoundError as exc:
            raise ERPNotFoundError(str(exc)) from exc

    def get_shifts(
        self,
        tenant_id: str,
        employee_id: str,
        date_from: date,
        date_to: date,
    ) -> list[dict[str, Any]]:
        return self._store.get_shifts(tenant_id, employee_id, date_from, date_to)

    def create_adjustment(
        self,
        *,
        tenant_id: str,
        idempotency_key: str,
        expected_record_version: int,
        adjustment_id: str,
        employee_id: str,
        payslip_id: str,
        run_id: str,
        gross_delta: Decimal,
        paye_delta: Decimal,
        uif_delta: Decimal,
        net_delta: Decimal,
        overtime_delta: Decimal,
        sunday_holiday_delta: Decimal,
        rule_ids: list[str],
        approved_by: str | None,
    ) -> tuple[int, dict[str, Any]]:
        try:
            code, payload, _ = self._store.apply_adjustment(
                tenant_id=tenant_id,
                idempotency_key=idempotency_key,
                expected_record_version=expected_record_version,
                adjustment_id=adjustment_id,
                employee_id=employee_id,
                payslip_id=payslip_id,
                run_id=run_id,
                gross_delta=gross_delta,
                paye_delta=paye_delta,
                uif_delta=uif_delta,
                net_delta=net_delta,
                overtime_delta=overtime_delta,
                sunday_holiday_delta=sunday_holiday_delta,
                rule_ids=rule_ids,
                approved_by=approved_by,
            )
        except StaleRecordConflictError as exc:
            raise ERPConflictError(exc.current_record_version, exc.current_payslip) from exc
        return code, payload
