import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Any

import psycopg

from mock_erp.schemas import fmt_money


class NotFoundError(Exception):
    """Raised when the requested tenant-scoped ERP record does not exist."""


class StaleRecordConflictError(Exception):
    """Raised when If-Match does not match the current payslip record_version."""

    def __init__(self, current_record_version: int, current_payslip: dict[str, Any]) -> None:
        super().__init__(f"Optimistic lock conflict: current version is {current_record_version}")
        self.current_record_version = current_record_version
        self.current_payslip = current_payslip


def _payslip_row_to_dict(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "payslip_id": row[0],
        "tenant_id": row[1],
        "employee_id": row[2],
        "pay_period": row[3],
        "age_band": row[4],
        "monthly_base_salary": fmt_money(row[5]),
        "ordinary_monthly_hours": fmt_money(row[6]),
        "ordinarily_works_sunday": bool(row[7]),
        "retirement_contrib_monthly": fmt_money(row[8]),
        "base_pay": fmt_money(row[9]),
        "overtime_pay": fmt_money(row[10]),
        "sunday_holiday_pay": fmt_money(row[11]),
        "gross_pay": fmt_money(row[12]),
        "paye": fmt_money(row[13]),
        "uif": fmt_money(row[14]),
        "net_pay": fmt_money(row[15]),
        "record_version": int(row[16]),
    }


_PAYSLIP_SELECT = """
    SELECT
        p.payslip_id, p.tenant_id, p.employee_id, p.pay_period,
        e.age_band, e.monthly_base_salary, e.ordinary_monthly_hours,
        e.ordinarily_works_sunday, e.retirement_contrib_monthly,
        p.base_pay, p.overtime_pay, p.sunday_holiday_pay,
        p.gross_pay, p.paye, p.uif, p.net_pay, p.record_version
    FROM payslips p
    JOIN employees e
      ON e.tenant_id = p.tenant_id
     AND e.employee_id = p.employee_id
"""


class PostgresERPStore:
    """Multi-tenant Postgres ERP store with optimistic locking & outbox ledger."""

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
            raise RuntimeError("DATABASE_URL is not configured for PostgresERPStore")
        with psycopg.connect(self._db_url) as conn:
            yield conn

    def get_payslip(self, tenant_id: str, employee_id: str, pay_period: str) -> dict[str, Any]:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                _PAYSLIP_SELECT
                + " WHERE p.tenant_id = %s AND p.employee_id = %s AND p.pay_period = %s",
                (tenant_id, employee_id, pay_period),
            )
            row = cur.fetchone()
        if row is None:
            raise NotFoundError(
                f"Payslip not found for tenant={tenant_id} emp={employee_id} period={pay_period}"
            )
        return _payslip_row_to_dict(row)

    def get_employee_owner(self, employee_id: str) -> str | None:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT tenant_id FROM employees WHERE employee_id = %s LIMIT 1",
                (employee_id,),
            )
            row = cur.fetchone()
        return str(row[0]) if row else None

    def get_shifts(
        self,
        tenant_id: str,
        employee_id: str,
        date_from: date,
        date_to: date,
    ) -> list[dict[str, Any]]:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT shift_id, tenant_id, employee_id, shift_date,
                       day_type, hours_worked, is_overtime
                FROM shift_records
                WHERE tenant_id = %s
                  AND employee_id = %s
                  AND shift_date >= %s
                  AND shift_date <= %s
                ORDER BY shift_date ASC, shift_id ASC
                """,
                (tenant_id, employee_id, date_from, date_to),
            )
            rows = cur.fetchall()
        return [
            {
                "shift_id": r[0],
                "tenant_id": r[1],
                "employee_id": r[2],
                "shift_date": r[3].isoformat(),
                "day_type": r[4],
                "hours_worked": fmt_money(r[5]),
                "is_overtime": bool(r[6]),
            }
            for r in rows
        ]

    def apply_adjustment(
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
        overtime_delta: Decimal = Decimal("0.00"),
        sunday_holiday_delta: Decimal = Decimal("0.00"),
        rule_ids: list[str],
        approved_by: str | None = None,
    ) -> tuple[int, dict[str, Any], int]:
        request_payload = {
            "adjustment_id": adjustment_id,
            "employee_id": employee_id,
            "payslip_id": payslip_id,
            "run_id": run_id,
            "expected_record_version": expected_record_version,
            "gross_delta": fmt_money(gross_delta),
            "paye_delta": fmt_money(paye_delta),
            "uif_delta": fmt_money(uif_delta),
            "net_delta": fmt_money(net_delta),
            "overtime_delta": fmt_money(overtime_delta),
            "sunday_holiday_delta": fmt_money(sunday_holiday_delta),
            "rule_ids": rule_ids,
            "approved_by": approved_by,
        }

        with self._connection() as conn:
            try:
                with conn.cursor() as cur:
                    # 1. Check idempotency ledger BEFORE optimistic lock so retries
                    # after a post-commit HTTP 500 return the stored result cleanly.
                    cur.execute(
                        """
                        SELECT status, response_payload
                        FROM idempotency_outbox
                        WHERE tenant_id = %s AND idempotency_key = %s
                        FOR UPDATE
                        """,
                        (tenant_id, idempotency_key),
                    )
                    existing = cur.fetchone()
                    if existing is not None and existing[0] == "COMMITTED":
                        stored = (
                            existing[1]
                            if isinstance(existing[1], dict)
                            else json.loads(existing[1])
                        )
                        stored["replayed"] = True
                        conn.commit()
                        return 200, stored, int(stored["record_version"])

                    # 2. Lock target payslip and verify tenant ownership.
                    cur.execute(
                        _PAYSLIP_SELECT
                        + " WHERE p.payslip_id = %s AND p.tenant_id = %s"
                        " AND p.employee_id = %s FOR UPDATE OF p",
                        (payslip_id, tenant_id, employee_id),
                    )
                    ps_row = cur.fetchone()
                    if ps_row is None:
                        conn.rollback()
                        raise NotFoundError(
                            f"Payslip {payslip_id} not found for tenant={tenant_id}"
                        )

                    current = _payslip_row_to_dict(ps_row)
                    current_ver = int(current["record_version"])

                    # 2b. Re-check idempotency ledger AFTER acquiring the payslip row lock
                    # so simultaneous same-key requests return 200 replay instead of 409.
                    cur.execute(
                        """
                        SELECT status, response_payload
                        FROM idempotency_outbox
                        WHERE tenant_id = %s AND idempotency_key = %s
                        FOR UPDATE
                        """,
                        (tenant_id, idempotency_key),
                    )
                    rechecked = cur.fetchone()
                    if rechecked is not None and rechecked[0] == "COMMITTED":
                        stored = (
                            rechecked[1]
                            if isinstance(rechecked[1], dict)
                            else json.loads(rechecked[1])
                        )
                        stored["replayed"] = True
                        conn.commit()
                        return 200, stored, int(stored["record_version"])

                    # 3. Optimistic lock check (If-Match / record_version).
                    if current_ver != expected_record_version:
                        conn.rollback()
                        raise StaleRecordConflictError(current_ver, current)

                    # 4. Write PENDING outbox entry (UNIQUE tenant_id, idempotency_key).
                    cur.execute(
                        """
                        INSERT INTO idempotency_outbox (
                            tenant_id, idempotency_key, run_id, tool_name,
                            request_payload, status
                        )
                        VALUES (%s, %s, %s, 'create_payroll_adjustment', %s::jsonb, 'PENDING')
                        ON CONFLICT (tenant_id, idempotency_key) DO UPDATE SET
                            status = 'PENDING',
                            updated_at = NOW()
                        """,
                        (tenant_id, idempotency_key, run_id, json.dumps(request_payload)),
                    )

                    # 5. Insert immutable payroll adjustment row.
                    cur.execute(
                        """
                        INSERT INTO payroll_adjustments (
                            adjustment_id, tenant_id, employee_id, payslip_id,
                            idempotency_key, run_id, gross_delta, paye_delta,
                            uif_delta, net_delta, rule_ids, approved_by
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            adjustment_id,
                            tenant_id,
                            employee_id,
                            payslip_id,
                            idempotency_key,
                            run_id,
                            gross_delta,
                            paye_delta,
                            uif_delta,
                            net_delta,
                            rule_ids,
                            approved_by,
                        ),
                    )

                    # 6. Update payslip totals and bump record_version.
                    new_ver = current_ver + 1
                    cur.execute(
                        """
                        UPDATE payslips
                        SET overtime_pay = overtime_pay + %s,
                            sunday_holiday_pay = sunday_holiday_pay + %s,
                            gross_pay = gross_pay + %s,
                            paye = paye + %s,
                            uif = uif + %s,
                            net_pay = net_pay + %s,
                            record_version = %s,
                            updated_at = NOW()
                        WHERE payslip_id = %s AND tenant_id = %s
                        """,
                        (
                            overtime_delta,
                            sunday_holiday_delta,
                            gross_delta,
                            paye_delta,
                            uif_delta,
                            net_delta,
                            new_ver,
                            payslip_id,
                            tenant_id,
                        ),
                    )

                    response_payload = {
                        "adjustment_id": adjustment_id,
                        "tenant_id": tenant_id,
                        "employee_id": employee_id,
                        "payslip_id": payslip_id,
                        "idempotency_key": idempotency_key,
                        "run_id": run_id,
                        "gross_delta": fmt_money(gross_delta),
                        "paye_delta": fmt_money(paye_delta),
                        "uif_delta": fmt_money(uif_delta),
                        "net_delta": fmt_money(net_delta),
                        "rule_ids": list(rule_ids),
                        "approved_by": approved_by,
                        "record_version": new_ver,
                        "replayed": False,
                    }

                    # 7. Mark outbox COMMITTED with stored response payload.
                    cur.execute(
                        """
                        UPDATE idempotency_outbox
                        SET status = 'COMMITTED',
                            response_payload = %s::jsonb,
                            updated_at = NOW()
                        WHERE tenant_id = %s AND idempotency_key = %s
                        """,
                        (json.dumps(response_payload), tenant_id, idempotency_key),
                    )
                conn.commit()
                return 201, response_payload, new_ver
            except StaleRecordConflictError:
                raise
            except NotFoundError:
                raise
            except Exception:
                conn.rollback()
                raise

    def mutate_payslip(
        self,
        *,
        tenant_id: str,
        payslip_id: str,
        updates: dict[str, Decimal | None],
    ) -> dict[str, Any]:
        allowed = (
            "base_pay",
            "overtime_pay",
            "sunday_holiday_pay",
            "gross_pay",
            "paye",
            "uif",
            "net_pay",
        )
        set_clauses = ["record_version = record_version + 1", "updated_at = NOW()"]
        params: list[Any] = []
        for field in allowed:
            val = updates.get(field)
            if val is not None:
                set_clauses.append(f"{field} = %s")
                params.append(val)

        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    UPDATE payslips
                    SET {', '.join(set_clauses)}
                    WHERE payslip_id = %s AND tenant_id = %s
                    RETURNING employee_id, pay_period
                    """,
                    (*params, payslip_id, tenant_id),
                )
                row = cur.fetchone()
            if row is None:
                conn.rollback()
                raise NotFoundError(f"Payslip {payslip_id} not found for tenant={tenant_id}")
            conn.commit()
            emp_id, period = row[0], row[1]
        return self.get_payslip(tenant_id, emp_id, period)
