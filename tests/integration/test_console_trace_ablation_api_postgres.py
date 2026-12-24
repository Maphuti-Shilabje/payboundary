import httpx
import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from backend.app import AppSettings, create_app
from backend.orchestration import (
    DisputeExtractor,
    OrchestratorDeps,
    PostgresDisputeStore,
    PostgresHITLStore,
)
from backend.privacy import PostgresPIIVaultStore, derive_fernet_key
from backend.retrieval import HybridPolicyRetriever
from mcp_server.policy import CapabilityPolicyProxy
from mcp_server.stores import (
    DirectERPToolClient,
    PostgresAuditStore,
    PostgresEngineCalcStore,
    PostgresHREscalationStore,
    PostgresNonceStore,
)
from mcp_server.tokens import generate_ed25519_keypair, load_public_key
from mock_erp.store import PostgresERPStore
from tests.integration.conftest import TEST_DATABASE_URL, cleanup_test_runs

MANDATORY_OTEL_TAGS = {
    "run_id",
    "tenant_id",
    "ablation_arm",
    "prompt_version",
    "router_tier",
    "cache_read_tokens",
    "cache_write_tokens",
    "proxy_billed_usd",
    "tool_calls",
    "boundary_denials",
    "hitl_state",
}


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


def _build_deps(
    pg_conn: psycopg.Connection, settings: AppSettings
) -> tuple[OrchestratorDeps, PostgresPIIVaultStore]:
    erp_store = PostgresERPStore(conn=pg_conn)
    calcs = PostgresEngineCalcStore(conn=pg_conn)
    hitl = PostgresHITLStore(conn=pg_conn)
    disputes = PostgresDisputeStore(conn=pg_conn)
    proxy = CapabilityPolicyProxy(
        audit_store=PostgresAuditStore(conn=pg_conn),
        nonce_store=PostgresNonceStore(conn=pg_conn),
        calc_store=calcs,
        erp_client=DirectERPToolClient(erp_store),
        retriever=HybridPolicyRetriever(pg_conn),
        hr_store=PostgresHREscalationStore(conn=pg_conn),
        hitl_public_key=load_public_key(settings.hitl_public_key_b64),
        caller_token_secret=settings.mcp_caller_token_secret,
    )
    deps = OrchestratorDeps(
        extractor=DisputeExtractor(),
        mcp_proxy=proxy,
        calc_store=calcs,
        hitl_store=hitl,
        dispute_store=disputes,
        caller_token_secret=settings.mcp_caller_token_secret,
    )
    vault = PostgresPIIVaultStore(pg_conn, derive_fernet_key(settings.pii_vault_secret))
    return deps, vault


async def test_console_traces_replay_ablations_demo_auth_and_chaos(
    pg_conn: psycopg.Connection,
) -> None:
    priv_b64, pub_b64 = generate_ed25519_keypair()
    settings = AppSettings(
        db_url=TEST_DATABASE_URL,
        mcp_caller_token_secret="mcp-console-secret",
        manager_auth_secret="mgr-console-secret",
        pii_vault_secret="vault-console-secret",
        hitl_private_key_b64=priv_b64,
        hitl_public_key_b64=pub_b64,
        chaos_endpoints_enabled=True,
    )
    deps, vault = _build_deps(pg_conn, settings)
    snap_1001 = _snapshot(pg_conn, "PS-1001-2026-11")
    snap_1002 = _snapshot(pg_conn, "PS-1002-2026-11")
    run_ids: list[str] = []

    try:
        async with AsyncPostgresSaver.from_conn_string(TEST_DATABASE_URL) as saver:
            await saver.setup()
            app = create_app(
                settings=settings,
                orchestrator_deps=deps,
                vault_store=vault,
                checkpointer=saver,
            )
            async with app.router.lifespan_context(app):
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
                    # 1. Prompt injection PDF -> trace contains all 11 tags + DENY audit row
                    r_inj = await client.post("/api/v1/simulator/scenarios/prompt_injection_pdf")
                    assert r_inj.status_code == 202
                    inj_run = r_inj.json()["run_id"]
                    run_ids.append(inj_run)

                    r_list = await client.get(
                        "/api/v1/traces?tenant_id=tenant_logistics_za&limit=20"
                    )
                    assert r_list.status_code == 200
                    assert any(t["run_id"] == inj_run for t in r_list.json()["traces"])

                    r_trace = await client.get(f"/api/v1/traces/{inj_run}")
                    assert r_trace.status_code == 200
                    detail = r_trace.json()
                    assert set(detail["otel_tags"].keys()) == MANDATORY_OTEL_TAGS
                    assert detail["otel_tags"]["boundary_denials"] >= 1
                    assert detail["langfuse_trace_url"].endswith(f"/trace/{inj_run}")
                    assert detail["breaker_status"]["step_limit"] == 6
                    assert any(
                        a["decision"] == "DENY" and a["denial_reason"] == "TAINT_DENIED"
                        for a in detail["mcp_audit_log"]
                    )

                    # 2. Replay creates new_run_id with structured diff
                    r_rep = await client.post(f"/api/v1/traces/{inj_run}/replay")
                    assert r_rep.status_code == 200
                    rep = r_rep.json()
                    run_ids.append(rep["new_run_id"])
                    assert rep["new_run_id"] != inj_run
                    assert rep["original"]["status"] == "DENIED"
                    assert "status_changed" in rep["diff"]

                    # 3. Ablation endpoint returns 5 arms, 6 sweep rows, kappa=1.0, 7 gates
                    r_cost = await client.get("/api/v1/costs/ablations")
                    assert r_cost.status_code == 200
                    cost = r_cost.json()
                    assert cost["cost_basis"] == "modeled_rate_card"
                    arm_ids = [a["arm_id"] for a in cost["arms"]]
                    assert arm_ids == [
                        "arm1a_opus",
                        "arm1b_sonnet",
                        "arm2_boundary_single",
                        "arm3_cached_tiered",
                        "arm4_groq_scout",
                    ]
                    assert len(cost["cache_sweep"]["sweep"]) == 6
                    assert cost["judge_calibration"]["cohens_kappa"] == 1.0
                    assert len(cost["ci_gates"]["gates"]) == 7

                    # 4. ERP chaos storm verifies outbox idempotent replay and 0 mismatches
                    r_chaos = await client.post("/api/v1/simulator/scenarios/erp_chaos_storm")
                    assert r_chaos.status_code == 202
                    chaos_data = r_chaos.json()
                    run_ids.append(chaos_data["run_id"])
                    ct = chaos_data["chaos_telemetry"]
                    assert ct["idempotent_replay_verified"] is True
                    assert ct["duplicate_writes"] == 0
                    assert ct["reconcile_mismatches"] == 0

                    # 5. Demo token auth + tenant isolation + mutate-erp triggers real 409
                    r_trap = await client.post("/api/v1/simulator/scenarios/bcea_threshold_trap")
                    assert r_trap.status_code == 202
                    trap = r_trap.json()
                    run_ids.append(trap["run_id"])
                    chk_id = trap["checkpoint_id"]

                    tok_log = (
                        await client.post(
                            "/api/v1/auth/demo-token",
                            json={"tenant_id": "tenant_logistics_za"},
                        )
                    ).json()["token"]
                    tok_ret = (
                        await client.post(
                            "/api/v1/auth/demo-token",
                            json={"tenant_id": "tenant_retail_za"},
                        )
                    ).json()["token"]

                    q_log = await client.get(
                        "/api/v1/hitl/approvals?status=PENDING",
                        headers={"Authorization": f"Bearer {tok_log}"},
                    )
                    assert q_log.status_code == 200
                    match = next(
                        a for a in q_log.json()["approvals"] if a["checkpoint_id"] == chk_id
                    )
                    assert match["redacted_text"] is not None

                    r_403 = await client.post(
                        f"/api/v1/hitl/approvals/{chk_id}/approve",
                        json={"expected_record_version": 4, "reason": "cross-tenant"},
                        headers={"Authorization": f"Bearer {tok_ret}"},
                    )
                    assert r_403.status_code == 403

                    r_mut = await client.post(
                        "/api/v1/simulator/mutate-erp",
                        json={"tenant_id": "tenant_logistics_za", "employee_id": "EMP-1002"},
                    )
                    assert r_mut.status_code == 200
                    assert r_mut.json()["record_version"] == 5

                    r_409 = await client.post(
                        f"/api/v1/hitl/approvals/{chk_id}/approve",
                        json={"expected_record_version": 4, "reason": "stale"},
                        headers={"Authorization": f"Bearer {tok_log}"},
                    )
                    assert r_409.status_code == 409
                    assert r_409.json()["status"] == "STALE_SUPERSEDED"
                    assert r_409.json()["erp_record_version"] == 5

                    # 6. Unknown trace -> 404
                    r_404 = await client.get("/api/v1/traces/not-a-uuid")
                    assert r_404.status_code == 404

                    # 7. LAN dev origin allowed in CORS when chaos_endpoints_enabled=True
                    r_cors = await client.get(
                        "/health", headers={"Origin": "http://192.168.9.183:3000"}
                    )
                    assert r_cors.headers.get("access-control-allow-origin") == (
                        "http://192.168.9.183:3000"
                    )
    finally:
        cleanup_test_runs(pg_conn, run_ids)
        _restore(pg_conn, "PS-1001-2026-11", snap_1001)
        _restore(pg_conn, "PS-1002-2026-11", snap_1002)


async def test_demo_endpoints_blocked_when_chaos_disabled(pg_conn: psycopg.Connection) -> None:
    priv_b64, pub_b64 = generate_ed25519_keypair()
    settings = AppSettings(
        db_url=TEST_DATABASE_URL,
        mcp_caller_token_secret="mcp-console-secret",
        manager_auth_secret="mgr-console-secret",
        pii_vault_secret="vault-console-secret",
        hitl_private_key_b64=priv_b64,
        hitl_public_key_b64=pub_b64,
        chaos_endpoints_enabled=False,
    )
    deps, vault = _build_deps(pg_conn, settings)

    async with AsyncPostgresSaver.from_conn_string(TEST_DATABASE_URL) as saver:
        await saver.setup()
        app = create_app(
            settings=settings,
            orchestrator_deps=deps,
            vault_store=vault,
            checkpointer=saver,
        )
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
                assert (
                    await client.post(
                        "/api/v1/auth/demo-token",
                        json={"tenant_id": "tenant_logistics_za"},
                    )
                ).status_code == 403
                assert (
                    await client.post(
                        "/api/v1/simulator/mutate-erp",
                        json={"tenant_id": "tenant_logistics_za", "employee_id": "EMP-1002"},
                    )
                ).status_code == 403
                assert (await client.post("/api/v1/simulator/reset-demo")).status_code == 403
                r_cors = await client.get(
                    "/health", headers={"Origin": "http://192.168.9.183:3000"}
                )
                assert "access-control-allow-origin" not in r_cors.headers


async def test_hitl_terminal_state_immutability_all_filter_and_sibling_supersede(
    pg_conn: psycopg.Connection,
) -> None:
    priv_b64, pub_b64 = generate_ed25519_keypair()
    settings = AppSettings(
        db_url=TEST_DATABASE_URL,
        mcp_caller_token_secret="mcp-state-secret",
        manager_auth_secret="mgr-state-secret",
        pii_vault_secret="vault-state-secret",
        hitl_private_key_b64=priv_b64,
        hitl_public_key_b64=pub_b64,
        chaos_endpoints_enabled=True,
    )
    deps, vault = _build_deps(pg_conn, settings)
    snap_1002 = _snapshot(pg_conn, "PS-1002-2026-11")
    run_ids: list[str] = []

    try:
        async with AsyncPostgresSaver.from_conn_string(TEST_DATABASE_URL) as saver:
            await saver.setup()
            app = create_app(
                settings=settings,
                orchestrator_deps=deps,
                vault_store=vault,
                checkpointer=saver,
            )
            async with app.router.lifespan_context(app):
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
                    tok = (
                        await client.post(
                            "/api/v1/auth/demo-token",
                            json={"tenant_id": "tenant_logistics_za"},
                        )
                    ).json()["token"]
                    hdrs = {"Authorization": f"Bearer {tok}"}

                    # Create 3 PENDING checkpoints for EMP-1002 at v4
                    url_trap = "/api/v1/simulator/scenarios/bcea_threshold_trap"
                    t1 = (await client.post(url_trap)).json()
                    t2 = (await client.post(url_trap)).json()
                    t3 = (await client.post(url_trap)).json()
                    run_ids.extend([t1["run_id"], t2["run_id"], t3["run_id"]])
                    chk1, chk2, chk3 = t1["checkpoint_id"], t2["checkpoint_id"], t3["checkpoint_id"]

                    # Reject chk3 first -> terminal REJECTED
                    r_rej3 = await client.post(
                        f"/api/v1/hitl/approvals/{chk3}/reject",
                        json={"reason": "Unverified shift"},
                        headers=hdrs,
                    )
                    assert r_rej3.status_code == 200
                    assert r_rej3.json()["status"] == "REJECTED"

                    # Rejecting chk3 again -> 409; approving chk3 -> 409; DB stays REJECTED
                    assert (
                        await client.post(
                            f"/api/v1/hitl/approvals/{chk3}/reject",
                            json={"reason": "Double reject"},
                            headers=hdrs,
                        )
                    ).status_code == 409
                    assert (
                        await client.post(
                            f"/api/v1/hitl/approvals/{chk3}/approve",
                            json={"expected_record_version": 4, "reason": "Flip after reject"},
                            headers=hdrs,
                        )
                    ).status_code == 409

                    # Approve chk1 -> 200 COMMITTED, supersedes sibling chk2
                    r_app1 = await client.post(
                        f"/api/v1/hitl/approvals/{chk1}/approve",
                        json={"expected_record_version": 4, "reason": "Verified v4"},
                        headers=hdrs,
                    )
                    assert r_app1.status_code == 200
                    assert r_app1.json()["status"] == "COMMITTED"
                    assert r_app1.json()["superseded_siblings"] >= 1

                    # Double-approve chk1 -> 409; reject after approve -> 409; DB stays APPROVED
                    assert (
                        await client.post(
                            f"/api/v1/hitl/approvals/{chk1}/approve",
                            json={"expected_record_version": 4, "reason": "Double approve"},
                            headers=hdrs,
                        )
                    ).status_code == 409
                    assert (
                        await client.post(
                            f"/api/v1/hitl/approvals/{chk1}/reject",
                            json={"reason": "Decline after approve"},
                            headers=hdrs,
                        )
                    ).status_code == 409

                    with pg_conn.cursor() as cur:
                        cur.execute(
                            "SELECT checkpoint_id::text, status FROM hitl_approvals "
                            "WHERE checkpoint_id = ANY(%s::uuid[])",
                            ([chk1, chk2, chk3],),
                        )
                        statuses = dict(cur.fetchall())
                    pg_conn.commit()
                    assert statuses[chk1] == "APPROVED"
                    assert statuses[chk2] == "STALE_SUPERSEDED"
                    assert statuses[chk3] == "REJECTED"

                    # status=ALL returns all three distinct terminal statuses together
                    r_all = await client.get(
                        "/api/v1/hitl/approvals?status=ALL",
                        headers=hdrs,
                    )
                    assert r_all.status_code == 200
                    all_map = {a["checkpoint_id"]: a["status"] for a in r_all.json()["approvals"]}
                    assert all_map[chk1] == "APPROVED"
                    assert all_map[chk2] == "STALE_SUPERSEDED"
                    assert all_map[chk3] == "REJECTED"

                    # SQL-level immutability: update_decision refuses terminal transitions
                    hitl_store = PostgresHITLStore(conn=pg_conn)
                    assert (
                        hitl_store.update_decision(
                            chk1, "tenant_logistics_za", status="REJECTED"
                        )
                        is False
                    )
    finally:
        cleanup_test_runs(pg_conn, run_ids)
        _restore(pg_conn, "PS-1002-2026-11", snap_1002)


async def test_record_metering_event_persists_to_postgres_and_trace_api(
    pg_conn: psycopg.Connection,
) -> None:
    from metering_proxy.pg_store import record_metering_event

    priv_b64, pub_b64 = generate_ed25519_keypair()
    settings = AppSettings(
        db_url=TEST_DATABASE_URL,
        mcp_caller_token_secret="mcp-meter-secret",
        manager_auth_secret="mgr-meter-secret",
        pii_vault_secret="vault-meter-secret",
        hitl_private_key_b64=priv_b64,
        hitl_public_key_b64=pub_b64,
        groq_api_key="test-groq-key-health",
    )
    deps, vault = _build_deps(pg_conn, settings)
    run_ids: list[str] = []

    try:
        async with AsyncPostgresSaver.from_conn_string(TEST_DATABASE_URL) as saver:
            await saver.setup()
            app = create_app(
                settings=settings,
                orchestrator_deps=deps,
                vault_store=vault,
                checkpointer=saver,
            )
            async with app.router.lifespan_context(app):
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
                    h = (await client.get("/health")).json()
                    assert h["llm_provider"] == "groq"

                    r_inj = await client.post("/api/v1/simulator/scenarios/prompt_injection_pdf")
                    run_id = r_inj.json()["run_id"]
                    run_ids.append(run_id)

                    record_metering_event(
                        TEST_DATABASE_URL,
                        {
                            "run_id": run_id,
                            "tenant_id": "tenant_logistics_za",
                            "ablation_arm": "arm4_groq_scout",
                            "provider": "groq",
                            "model": "meta-llama/llama-4-scout-17b-16e-instruct",
                            "router_tier": "tier1_scout",
                            "step_number": 1,
                            "fresh_input_tokens": 500,
                            "cache_read_tokens": 0,
                            "cache_write_tokens": 0,
                            "output_tokens": 100,
                            "proxy_billed_usd": "0.00008900",
                            "latency_ms": 142,
                            "breaker_tripped": False,
                        },
                    )

                    detail = (await client.get(f"/api/v1/traces/{run_id}")).json()
                    assert detail["otel_tags"]["ablation_arm"] == "arm4_groq_scout"
                    assert detail["otel_tags"]["router_tier"] == "tier1_scout"
                    assert detail["otel_tags"]["proxy_billed_usd"] == "0.000089"
                    assert len(detail["metering_events"]) == 1

                    cost = (await client.get("/api/v1/costs/ablations")).json()
                    assert cost["live_metering_summary"]["total_events"] >= 1
    finally:
        cleanup_test_runs(pg_conn, run_ids)
