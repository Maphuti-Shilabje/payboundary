import asyncio
import threading
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import psycopg
import pytest

from chaos_proxy.app import create_app as create_chaos_app
from chaos_proxy.profiles import ChaosProfileName
from mcp_server.http_erp import (
    ERPBreakerTrippedError,
    ERPExhaustedError,
    ResilientHTTPErpClient,
)
from mcp_server.policy import ERPConflictError
from mock_erp.app import create_app as create_erp_app
from mock_erp.store import PostgresERPStore
from tests.integration.conftest import cleanup_test_runs, insert_test_dispute


class _SyncASGIBridge(httpx.BaseTransport):
    def __init__(self, app) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://chaos_proxy:8002",
        )
        self._closed = False

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        fut = asyncio.run_coroutine_threadsafe(
            self._client.request(
                request.method,
                str(request.url),
                headers=dict(request.headers),
                content=request.read(),
            ),
            self._loop,
        )
        resp = fut.result(timeout=15.0)
        return httpx.Response(
            status_code=resp.status_code,
            headers=dict(resp.headers),
            content=resp.content,
        )

    def close(self) -> None:
        # Individual httpx.Client context managers call close(); keep bridge alive until shutdown().
        return

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        asyncio.run_coroutine_threadsafe(self._client.aclose(), self._loop).result(timeout=5.0)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5.0)


def _snapshot(pg_conn: psycopg.Connection, payslip_id: str) -> tuple:
    with pg_conn.cursor() as cur:
        cur.execute(
            """
            SELECT base_pay, overtime_pay, sunday_holiday_pay, gross_pay, paye, uif, net_pay,
                   record_version
            FROM payslips WHERE payslip_id = %s
            """,
            (payslip_id,),
        )
        row = cur.fetchone()
    pg_conn.commit()
    return row


def _restore(pg_conn: psycopg.Connection, payslip_id: str, snap: tuple) -> None:
    with pg_conn.cursor() as cur:
        cur.execute(
            """
            UPDATE payslips
            SET base_pay = %s, overtime_pay = %s, sunday_holiday_pay = %s,
                gross_pay = %s, paye = %s, uif = %s, net_pay = %s,
                record_version = %s, updated_at = NOW()
            WHERE payslip_id = %s
            """,
            (*snap, payslip_id),
        )
    pg_conn.commit()


def test_chaos_proxy_429_post_commit_500_stale_409_and_reconcile(
    pg_conn: psycopg.Connection,
) -> None:
    erp_store = PostgresERPStore(conn=pg_conn)
    erp_app = create_erp_app(store=erp_store, chaos_enabled=True)
    chaos_app = create_chaos_app(
        upstream_url="http://mock_erp:8003",
        upstream_transport=httpx.ASGITransport(app=erp_app),
        chaos_enabled=True,
    )
    bridge = _SyncASGIBridge(chaos_app)
    snap_1001 = _snapshot(pg_conn, "PS-1001-2026-11")
    snap_1002 = _snapshot(pg_conn, "PS-1002-2026-11")
    run_ids: list[str] = []

    try:
        # 1. post_commit_500 + 3x replay -> exactly 1 row in adjustments & outbox
        r_pc = insert_test_dispute(pg_conn, tenant_id="tenant_logistics_za", employee_id="EMP-1001")
        run_ids.append(r_pc)
        pc_client = ResilientHTTPErpClient(
            transport=bridge,
            max_retries=3,
            base_backoff_s=0.0,
            chaos_profile=ChaosProfileName.POST_COMMIT_500.value,
        )
        idem = f"idem-pc500-{r_pc}"
        code, payload = pc_client.create_adjustment(
            tenant_id="tenant_logistics_za",
            idempotency_key=idem,
            expected_record_version=1,
            adjustment_id=f"ADJ-PC-{r_pc[:8]}",
            employee_id="EMP-1001",
            payslip_id="PS-1001-2026-11",
            run_id=r_pc,
            gross_delta=Decimal("2528.21"),
            paye_delta=Decimal("455.08"),
            uif_delta=Decimal("25.28"),
            net_delta=Decimal("2047.85"),
            overtime_delta=Decimal("1338.46"),
            sunday_holiday_delta=Decimal("1189.75"),
            rule_ids=["BCEA_S6_3_ELIGIBLE", "BCEA_S10_OT_1_5X"],
            approved_by=None,
        )
        # First call hit post-commit 500, retried with same key, got 200 replayed!
        assert code == 200
        assert payload["replayed"] is True

        # Replay 2 more times
        for _ in range(2):
            c2, p2 = pc_client.create_adjustment(
                tenant_id="tenant_logistics_za",
                idempotency_key=idem,
                expected_record_version=1,
                adjustment_id=f"ADJ-PC-{r_pc[:8]}",
                employee_id="EMP-1001",
                payslip_id="PS-1001-2026-11",
                run_id=r_pc,
                gross_delta=Decimal("2528.21"),
                paye_delta=Decimal("455.08"),
                uif_delta=Decimal("25.28"),
                net_delta=Decimal("2047.85"),
                overtime_delta=Decimal("1338.46"),
                sunday_holiday_delta=Decimal("1189.75"),
                rule_ids=["BCEA_S6_3_ELIGIBLE", "BCEA_S10_OT_1_5X"],
                approved_by=None,
            )
            assert c2 == 200
            assert p2["replayed"] is True

        # 2. rate_limit_429_burst recovers and writes once
        _restore(pg_conn, "PS-1001-2026-11", snap_1001)
        r_429 = insert_test_dispute(
            pg_conn, tenant_id="tenant_logistics_za", employee_id="EMP-1001"
        )
        run_ids.append(r_429)
        rl_client = ResilientHTTPErpClient(
            transport=bridge,
            max_retries=3,
            base_backoff_s=0.0,
            chaos_profile=ChaosProfileName.RATE_LIMIT_429_BURST.value,
        )
        c_rl, _ = rl_client.create_adjustment(
            tenant_id="tenant_logistics_za",
            idempotency_key=f"idem-429-{r_429}",
            expected_record_version=1,
            adjustment_id=f"ADJ-RL-{r_429[:8]}",
            employee_id="EMP-1001",
            payslip_id="PS-1001-2026-11",
            run_id=r_429,
            gross_delta=Decimal("100.00"),
            paye_delta=Decimal("18.00"),
            uif_delta=Decimal("1.00"),
            net_delta=Decimal("81.00"),
            overtime_delta=Decimal("100.00"),
            sunday_holiday_delta=Decimal("0.00"),
            rule_ids=["BCEA_S10_OT_1_5X"],
            approved_by=None,
        )
        assert c_rl == 201

        # 3. stale_record_bump triggers 409 Conflict with zero mutation
        r_stale = insert_test_dispute(
            pg_conn, tenant_id="tenant_logistics_za", employee_id="EMP-1002"
        )
        run_ids.append(r_stale)
        stale_client = ResilientHTTPErpClient(
            transport=bridge,
            max_retries=2,
            base_backoff_s=0.0,
            chaos_profile=ChaosProfileName.STALE_RECORD_BUMP.value,
        )
        with pytest.raises(ERPConflictError) as exc_info:
            stale_client.create_adjustment(
                tenant_id="tenant_logistics_za",
                idempotency_key=f"idem-stale-{r_stale}",
                expected_record_version=4,
                adjustment_id=f"ADJ-ST-{r_stale[:8]}",
                employee_id="EMP-1002",
                payslip_id="PS-1002-2026-11",
                run_id=r_stale,
                gross_delta=Decimal("3481.54"),
                paye_delta=Decimal("905.20"),
                uif_delta=Decimal("0.00"),
                net_delta=Decimal("2576.34"),
                overtime_delta=Decimal("1684.62"),
                sunday_holiday_delta=Decimal("1796.92"),
                rule_ids=["BCEA_S6_3_ELIGIBLE"],
                approved_by="mgr-1",
            )
        assert exc_info.value.current_record_version == 5

        # 4. malformed_json exhausts retries; infinite_pagination trips breaker
        bad_client = ResilientHTTPErpClient(
            transport=bridge,
            max_retries=2,
            base_backoff_s=0.0,
            chaos_profile=ChaosProfileName.MALFORMED_JSON.value,
        )
        with pytest.raises(ERPExhaustedError):
            bad_client.get_shifts(
                "tenant_logistics_za", "EMP-1001", date(2026, 11, 1), date(2026, 11, 30)
            )

        loop_client = ResilientHTTPErpClient(
            transport=bridge,
            max_retries=1,
            base_backoff_s=0.0,
            max_pages=6,
            chaos_profile=ChaosProfileName.INFINITE_PAGINATION.value,
        )
        with pytest.raises(ERPBreakerTrippedError):
            loop_client.get_shifts(
                "tenant_logistics_za", "EMP-1001", date(2026, 11, 1), date(2026, 11, 30)
            )

        # 5. SQL reconciliation must return 0 rows and exact counts match
        with pg_conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM payroll_adjustments WHERE run_id = %s", (r_pc,))
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT COUNT(*) FROM payroll_adjustments WHERE run_id = %s", (r_429,))
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT COUNT(*) FROM payroll_adjustments WHERE run_id = %s", (r_stale,))
            assert cur.fetchone()[0] == 0
            cur.execute(Path("migrations/reconcile_outbox.sql").read_text(encoding="utf-8"))
            assert cur.fetchall() == []
    finally:
        bridge.shutdown()
        cleanup_test_runs(pg_conn, run_ids)
        _restore(pg_conn, "PS-1001-2026-11", snap_1001)
        _restore(pg_conn, "PS-1002-2026-11", snap_1002)
