from decimal import Decimal

import httpx
import psycopg

from mock_erp.app import create_app
from mock_erp.store import PostgresERPStore
from tests.integration.conftest import cleanup_test_runs, insert_test_dispute


async def test_mock_erp_etag_idempotency_and_optimistic_locking(
    pg_conn: psycopg.Connection,
) -> None:
    store = PostgresERPStore(conn=pg_conn)
    app = create_app(store=store, chaos_enabled=True)
    run_id = insert_test_dispute(pg_conn, tenant_id="tenant_logistics_za", employee_id="EMP-1002")

    # Save original payslip state so seeded row is restored after test.
    with pg_conn.cursor() as cur:
        cur.execute(
            """
            SELECT base_pay, overtime_pay, sunday_holiday_pay, gross_pay, paye, uif, net_pay,
                   record_version
            FROM payslips WHERE payslip_id = 'PS-1002-2026-11'
            """
        )
        orig = cur.fetchone()

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://mock_erp") as client:
            # 1. GET returns ETag: "4" for seeded EMP-1002
            r = await client.get(
                "/erp/v1/employees/EMP-1002/payslips/2026-11",
                headers={"X-Tenant-Id": "tenant_logistics_za"},
            )
            assert r.status_code == 200
            assert r.headers["etag"] == '"4"'
            assert r.json()["gross_pay"] == "21900.00"

            # Cross-tenant GET returns 404
            r_cross = await client.get(
                "/erp/v1/employees/EMP-1002/payslips/2026-11",
                headers={"X-Tenant-Id": "tenant_retail_za"},
            )
            assert r_cross.status_code == 404

            # Shifts lookup
            r_shifts = await client.get(
                "/erp/v1/employees/EMP-1002/shifts?from=2026-11-01&to=2026-11-30",
                headers={"X-Tenant-Id": "tenant_logistics_za"},
            )
            assert r_shifts.status_code == 200
            assert len(r_shifts.json()["shifts"]) == 3

            # 2. Stale If-Match returns 409 Conflict with zero mutation
            body_stale = {
                "adjustment_id": f"ADJ-STALE-{run_id[:8]}",
                "employee_id": "EMP-1002",
                "payslip_id": "PS-1002-2026-11",
                "run_id": run_id,
                "gross_delta": "3481.54",
                "paye_delta": "905.20",
                "uif_delta": "0.00",
                "net_delta": "2576.34",
                "overtime_delta": "1684.62",
                "sunday_holiday_delta": "1796.92",
                "rule_ids": ["BCEA_S6_3_ELIGIBLE", "BCEA_S16_UNSCHEDULED_2X"],
                "approved_by": "mgr-01",
            }
            r_conflict = await client.post(
                "/erp/v1/adjustments",
                json=body_stale,
                headers={
                    "X-Tenant-Id": "tenant_logistics_za",
                    "Idempotency-Key": f"idem-stale-{run_id}",
                    "If-Match": '"3"',
                },
            )
            assert r_conflict.status_code == 409
            assert r_conflict.json()["current_record_version"] == 4

            # 3. Valid If-Match returns 201 and increments record_version to 5
            body_ok = {**body_stale, "adjustment_id": f"ADJ-OK-{run_id[:8]}"}
            idem_key = f"idem-ok-{run_id}"
            r_create = await client.post(
                "/erp/v1/adjustments",
                json=body_ok,
                headers={
                    "X-Tenant-Id": "tenant_logistics_za",
                    "Idempotency-Key": idem_key,
                    "If-Match": '"4"',
                },
            )
            assert r_create.status_code == 201
            assert r_create.headers["etag"] == '"5"'
            assert r_create.json()["replayed"] is False

            # 4. Idempotent replay (even with OLD If-Match: "4") returns 200 without duplicating
            r_replay = await client.post(
                "/erp/v1/adjustments",
                json=body_ok,
                headers={
                    "X-Tenant-Id": "tenant_logistics_za",
                    "Idempotency-Key": idem_key,
                    "If-Match": '"4"',
                },
            )
            assert r_replay.status_code == 200
            assert r_replay.json()["replayed"] is True
            assert r_replay.json()["adjustment_id"] == body_ok["adjustment_id"]

            # Verify exactly 1 row in payroll_adjustments and 1 COMMITTED row in outbox
            with pg_conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM payroll_adjustments WHERE run_id = %s",
                    (run_id,),
                )
                assert cur.fetchone()[0] == 1
                cur.execute(
                    "SELECT COUNT(*) FROM idempotency_outbox "
                    "WHERE run_id = %s AND status = 'COMMITTED'",
                    (run_id,),
                )
                assert cur.fetchone()[0] == 1

                # Reconcile SQL must return 0 rows
                from pathlib import Path

                sql = Path("migrations/reconcile_outbox.sql").read_text(encoding="utf-8")
                cur.execute(sql)
                assert cur.fetchall() == []

            # Verify mutation endpoint bumps version cleanly
            r_mut = await client.post(
                "/erp/v1/internal/payslips/PS-1002-2026-11/mutate",
                json={"overtime_pay": "100.00"},
                headers={"X-Tenant-Id": "tenant_logistics_za"},
            )
            assert r_mut.status_code == 200
            assert r_mut.json()["record_version"] == 6
            assert Decimal(r_mut.json()["overtime_pay"]) == Decimal("100.00")
    finally:
        cleanup_test_runs(pg_conn, [run_id])
        with pg_conn.cursor() as cur:
            cur.execute(
                """
                UPDATE payslips
                SET base_pay = %s, overtime_pay = %s, sunday_holiday_pay = %s,
                    gross_pay = %s, paye = %s, uif = %s, net_pay = %s,
                    record_version = %s, updated_at = NOW()
                WHERE payslip_id = 'PS-1002-2026-11'
                """,
                orig,
            )
        pg_conn.commit()
