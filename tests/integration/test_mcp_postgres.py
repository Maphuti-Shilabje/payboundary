from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg

from backend.retrieval import HybridPolicyRetriever
from mcp_server.policy import CapabilityPolicyProxy, EngineCalculationRecord
from mcp_server.stores import (
    DirectERPToolClient,
    PostgresAuditStore,
    PostgresEngineCalcStore,
    PostgresHREscalationStore,
    PostgresNonceStore,
)
from mcp_server.tokens import (
    generate_ed25519_keypair,
    load_private_key,
    load_public_key,
    mint_caller_token,
    mint_checkpoint_token,
)
from mock_erp.store import PostgresERPStore
from tests.integration.conftest import cleanup_test_runs, insert_test_dispute


def test_mcp_postgres_audit_nonce_and_reconcile(pg_conn: psycopg.Connection) -> None:
    secret = "pg-integration-mcp-secret"
    priv_b64, pub_b64 = generate_ed25519_keypair()
    priv = load_private_key(priv_b64)
    pub = load_public_key(pub_b64)

    calcs = PostgresEngineCalcStore(conn=pg_conn)
    proxy = CapabilityPolicyProxy(
        audit_store=PostgresAuditStore(conn=pg_conn),
        nonce_store=PostgresNonceStore(conn=pg_conn),
        calc_store=calcs,
        erp_client=DirectERPToolClient(PostgresERPStore(conn=pg_conn)),
        retriever=HybridPolicyRetriever(pg_conn),
        hr_store=PostgresHREscalationStore(conn=pg_conn),
        hitl_public_key=pub,
        caller_token_secret=secret,
    )

    run_id = insert_test_dispute(pg_conn, tenant_id="tenant_logistics_za", employee_id="EMP-1002")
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
        tok = mint_caller_token(secret, tenant_id="tenant_logistics_za", run_id=run_id)
        calc_id = f"calc-{run_id[:12]}"
        calcs.save(
            EngineCalculationRecord(
                engine_calc_id=calc_id,
                run_id=run_id,
                tenant_id="tenant_logistics_za",
                employee_id="EMP-1002",
                payslip_id="PS-1002-2026-11",
                erp_record_version=4,
                gross_delta=Decimal("3481.54"),
                paye_delta=Decimal("905.20"),
                uif_delta=Decimal("0.00"),
                adjustment_delta=Decimal("2576.34"),
                requires_hitl=True,
                rule_ids=("BCEA_S6_3_ELIGIBLE", "BCEA_S16_UNSCHEDULED_2X"),
                compliance_flags=(),
                diff_payload={"overtime_delta": "1684.62", "sunday_holiday_delta": "1796.92"},
            )
        )

        # Denial without token -> 0 ERP writes
        r_deny = proxy.execute_tool(
            "create_payroll_adjustment",
            {
                "employee_id": "EMP-1002",
                "payslip_id": "PS-1002-2026-11",
                "engine_calc_id": calc_id,
                "adjustment_delta": "2576.34",
                "expected_record_version": 4,
                "idempotency_key": f"idem-{run_id}",
            },
            tok,
        )
        assert r_deny["error_code"] == "HITL_REQUIRED"

        # Valid Ed25519 token -> commits once
        chk = mint_checkpoint_token(
            priv,
            run_id=run_id,
            tenant_id="tenant_logistics_za",
            employee_id="EMP-1002",
            payslip_id="PS-1002-2026-11",
            engine_calc_id=calc_id,
            adjustment_delta="2576.34",
            erp_record_version=4,
            manager_id="mgr-za-01",
        )
        args = {
            "employee_id": "EMP-1002",
            "payslip_id": "PS-1002-2026-11",
            "engine_calc_id": calc_id,
            "adjustment_delta": "2576.34",
            "expected_record_version": 4,
            "idempotency_key": f"idem-{run_id}",
            "checkpoint_token": chk,
        }
        r_ok = proxy.execute_tool("create_payroll_adjustment", args, tok)
        assert r_ok["ok"] is True
        assert r_ok["erp_mutated"] is True

        # Reusing same Ed25519 token fails via consumed_checkpoint_nonces
        r_reuse = proxy.execute_tool("create_payroll_adjustment", args, tok)
        assert r_reuse["error_code"] == "INVALID_CHECKPOINT_TOKEN"

        # Verify audit rows & zero reconciliation mismatches
        with pg_conn.cursor() as cur:
            cur.execute(
                "SELECT decision, denial_reason FROM mcp_audit_log "
                "WHERE run_id = %s ORDER BY audit_id ASC",
                (run_id,),
            )
            audit_rows = cur.fetchall()
            assert audit_rows == [
                ("DENY", "HITL_REQUIRED"),
                ("ALLOW", None),
                ("DENY", "INVALID_CHECKPOINT_TOKEN"),
            ]
            cur.execute(Path("migrations/reconcile_outbox.sql").read_text(encoding="utf-8"))
            assert cur.fetchall() == []
            cur.execute(
                "SELECT COUNT(*) FROM payroll_adjustments WHERE run_id = %s",
                (run_id,),
            )
            assert cur.fetchone()[0] == 1

        # Policy citation lookup works scoped to tenant & date
        r_pol = proxy.execute_tool(
            "lookup_policy_citations",
            {"query": "BCEA earnings threshold", "incident_date": date(2026, 11, 14).isoformat()},
            tok,
        )
        assert r_pol["ok"] is True
        assert any(c["chunk_id"] == "bcea_s6_3_v2026" for c in r_pol["result"]["citations"])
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


async def test_mcp_stateless_http_health_and_tools_call(pg_conn: psycopg.Connection) -> None:
    import httpx

    from mcp_server.app import create_app

    secret = "pg-http-mcp-secret"
    _, pub_b64 = generate_ed25519_keypair()
    proxy = CapabilityPolicyProxy(
        audit_store=PostgresAuditStore(conn=pg_conn),
        nonce_store=PostgresNonceStore(conn=pg_conn),
        calc_store=PostgresEngineCalcStore(conn=pg_conn),
        erp_client=DirectERPToolClient(PostgresERPStore(conn=pg_conn)),
        retriever=HybridPolicyRetriever(pg_conn),
        hr_store=PostgresHREscalationStore(conn=pg_conn),
        hitl_public_key=load_public_key(pub_b64),
        caller_token_secret=secret,
    )
    run_id = insert_test_dispute(pg_conn, tenant_id="tenant_logistics_za", employee_id="EMP-1001")
    try:
        tok = mint_caller_token(secret, tenant_id="tenant_logistics_za", run_id=run_id)
        http_app = create_app(proxy=proxy)
        transport = httpx.ASGITransport(app=http_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://mcp") as client:
            assert (await client.get("/health")).status_code == 200
            r = await client.post(
                "/tools/call",
                json={
                    "tool_name": "get_employee_payslip",
                    "arguments": {"employee_id": "EMP-1001", "pay_period": "2026-11"},
                },
                headers={"X-Caller-Token": tok},
            )
            assert r.status_code == 200
            assert r.json()["ok"] is True
            assert r.json()["result"]["payslip_id"] == "PS-1001-2026-11"
    finally:
        cleanup_test_runs(pg_conn, [run_id])
