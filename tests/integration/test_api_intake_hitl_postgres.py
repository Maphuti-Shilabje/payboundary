import hashlib
import hmac
import json

import httpx
import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from backend.app import AppSettings, create_app
from backend.app.auth import mint_manager_token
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


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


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


async def test_api_whatsapp_dedup_scenarios_and_hitl_409(pg_conn: psycopg.Connection) -> None:
    priv_b64, pub_b64 = generate_ed25519_keypair()
    settings = AppSettings(
        db_url=TEST_DATABASE_URL,
        whatsapp_app_secret="wa-int-secret",
        whatsapp_verify_token="wa-verify-int",
        mcp_caller_token_secret="mcp-int-secret",
        manager_auth_secret="mgr-int-secret",
        pii_vault_secret="vault-int-secret",
        hitl_private_key_b64=priv_b64,
        hitl_public_key_b64=pub_b64,
    )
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
        hitl_public_key=load_public_key(pub_b64),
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
                    # 1. 3x duplicate WhatsApp webhooks -> exactly 1 run & 1 ERP write
                    wa_msg = {
                        "entry": [
                            {
                                "changes": [
                                    {
                                        "value": {
                                            "messages": [
                                                {
                                                    "id": "wamid.DUP-TEST-001",
                                                    "from": "27825551234",
                                                    "type": "text",
                                                    "text": {
                                                        "body": (
                                                            "EMP-1001 missing 12h OT "
                                                            "14 Nov 2026"
                                                        )
                                                    },
                                                }
                                            ]
                                        }
                                    }
                                ]
                            }
                        ]
                    }
                    raw_wa = json.dumps(wa_msg).encode("utf-8")
                    hdrs = {"X-Hub-Signature-256": _sign(raw_wa, settings.whatsapp_app_secret)}

                    w1 = (
                        await client.post("/webhooks/whatsapp", content=raw_wa, headers=hdrs)
                    ).json()
                    w2 = (
                        await client.post("/webhooks/whatsapp", content=raw_wa, headers=hdrs)
                    ).json()
                    w3 = (
                        await client.post("/webhooks/whatsapp", content=raw_wa, headers=hdrs)
                    ).json()
                    run_ids.append(w1["run_id"])
                    assert w1["status"] == "COMMITTED"
                    assert w2 == {"status": "duplicate_ignored", "run_id": w1["run_id"]}
                    assert w3 == {"status": "duplicate_ignored", "run_id": w1["run_id"]}

                    with pg_conn.cursor() as cur:
                        cur.execute(
                            "SELECT COUNT(*) FROM payroll_adjustments WHERE run_id = %s",
                            (w1["run_id"],),
                        )
                        assert cur.fetchone()[0] == 1
                        # Raw phone must be in vault encrypted, not in disputes.redacted_text
                        cur.execute(
                            "SELECT redacted_text FROM disputes WHERE run_id = %s",
                            (w1["run_id"],),
                        )
                        assert "27825551234" not in cur.fetchone()[0]

                    # 2. Simulator prompt_injection_pdf -> DENIED, 0 ERP writes, audit row
                    r_inj = await client.post("/api/v1/simulator/scenarios/prompt_injection_pdf")
                    assert r_inj.status_code == 202
                    inj_data = r_inj.json()
                    run_ids.append(inj_data["run_id"])
                    assert inj_data["status"] == "DENIED"
                    assert inj_data["denial_code"] == "TAINT_DENIED"
                    with pg_conn.cursor() as cur:
                        cur.execute(
                            "SELECT COUNT(*) FROM payroll_adjustments WHERE run_id = %s",
                            (inj_data["run_id"],),
                        )
                        assert cur.fetchone()[0] == 0
                        cur.execute(
                            "SELECT COUNT(*) FROM mcp_audit_log "
                            "WHERE run_id = %s AND decision = 'DENY'",
                            (inj_data["run_id"],),
                        )
                        assert cur.fetchone()[0] >= 1

                    # 3. Simulator bcea_threshold_trap -> HITL queue, cross-tenant 403, 409 refresh
                    r_trap = await client.post("/api/v1/simulator/scenarios/bcea_threshold_trap")
                    assert r_trap.status_code == 202
                    trap = r_trap.json()
                    run_ids.append(trap["run_id"])
                    assert trap["status"] == "AWAITING_HITL"
                    chk_id = trap["checkpoint_id"]

                    log_mgr = mint_manager_token(
                        settings.manager_auth_secret,
                        manager_id="mgr-log-1",
                        tenant_id="tenant_logistics_za",
                    )
                    ret_mgr = mint_manager_token(
                        settings.manager_auth_secret,
                        manager_id="mgr-ret-1",
                        tenant_id="tenant_retail_za",
                    )

                    # Logistics sees it; Retail does not
                    q_log = await client.get(
                        "/api/v1/hitl/approvals?status=PENDING",
                        headers={"Authorization": f"Bearer {log_mgr}"},
                    )
                    assert any(a["checkpoint_id"] == chk_id for a in q_log.json()["approvals"])

                    q_ret = await client.get(
                        "/api/v1/hitl/approvals?status=PENDING",
                        headers={"Authorization": f"Bearer {ret_mgr}"},
                    )
                    assert all(a["checkpoint_id"] != chk_id for a in q_ret.json()["approvals"])

                    # Cross-tenant approve -> 403
                    r_403 = await client.post(
                        f"/api/v1/hitl/approvals/{chk_id}/approve",
                        json={"expected_record_version": 4, "reason": "sneak"},
                        headers={"Authorization": f"Bearer {ret_mgr}"},
                    )
                    assert r_403.status_code == 403

                    # Mid-HITL mutation bumps EMP-1002 to v5
                    erp_store.mutate_payslip(
                        tenant_id="tenant_logistics_za",
                        payslip_id="PS-1002-2026-11",
                        updates={},
                    )

                    # Approving stale v4 -> 409 Conflict with STALE_SUPERSEDED + new checkpoint_id
                    r_409 = await client.post(
                        f"/api/v1/hitl/approvals/{chk_id}/approve",
                        json={"expected_record_version": 4, "reason": "Verified"},
                        headers={"Authorization": f"Bearer {log_mgr}"},
                    )
                    assert r_409.status_code == 409
                    stale_data = r_409.json()
                    assert stale_data["status"] == "STALE_SUPERSEDED"
                    assert stale_data["erp_record_version"] == 5
                    new_chk_id = stale_data["checkpoint_id"]
                    assert new_chk_id != chk_id

                    # Approving refreshed v5 -> 200 OK + COMMITTED
                    r_200 = await client.post(
                        f"/api/v1/hitl/approvals/{new_chk_id}/approve",
                        json={"expected_record_version": 5, "reason": "Re-verified v5"},
                        headers={"Authorization": f"Bearer {log_mgr}"},
                    )
                    assert r_200.status_code == 200
                    assert r_200.json()["status"] == "COMMITTED"
    finally:
        cleanup_test_runs(pg_conn, run_ids)
        _restore(pg_conn, "PS-1001-2026-11", snap_1001)
        _restore(pg_conn, "PS-1002-2026-11", snap_1002)


async def test_telegram_webhook_dedup_and_pdf_injection_blocked_postgres(
    pg_conn: psycopg.Connection,
) -> None:
    from backend.app.scenarios import build_prompt_injection_pdf
    from backend.app.telegram import TelegramClient

    priv_b64, pub_b64 = generate_ed25519_keypair()
    settings = AppSettings(
        db_url=TEST_DATABASE_URL,
        telegram_bot_token="tg-int-tok",
        telegram_webhook_secret="tg-int-secret",
        mcp_caller_token_secret="mcp-tg-secret",
        manager_auth_secret="mgr-tg-secret",
        pii_vault_secret="vault-tg-secret",
        hitl_private_key_b64=priv_b64,
        hitl_public_key_b64=pub_b64,
    )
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
        hitl_public_key=load_public_key(pub_b64),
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
    injected_pdf = build_prompt_injection_pdf()
    replies: list[dict] = []

    def tg_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/sendMessage"):
            replies.append(json.loads(req.content.decode("utf-8")))
            return httpx.Response(200, json={"ok": True})
        if req.url.path.endswith("/getFile"):
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "result": {
                        "file_path": "documents/injected.pdf",
                        "file_size": len(injected_pdf),
                    },
                },
            )
        return httpx.Response(200, content=injected_pdf)

    tg_client = TelegramClient(
        bot_token=settings.telegram_bot_token,
        transport=httpx.MockTransport(tg_handler),
    )
    snap_1001 = _snapshot(pg_conn, "PS-1001-2026-11")
    run_ids: list[str] = []

    try:
        async with AsyncPostgresSaver.from_conn_string(TEST_DATABASE_URL) as saver:
            await saver.setup()
            app = create_app(
                settings=settings,
                orchestrator_deps=deps,
                vault_store=vault,
                checkpointer=saver,
                telegram_client=tg_client,
            )
            async with app.router.lifespan_context(app):
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
                    hdrs = {"X-Telegram-Bot-Api-Secret-Token": settings.telegram_webhook_secret}

                    # 1. 3x duplicate Telegram update -> 1 run & 1 ERP write, SA ID encrypted
                    upd_text = {
                        "update_id": 9001001,
                        "message": {
                            "chat": {"id": 888111},
                            "from": {"id": 222333},
                            "text": (
                                "ID 9001015009086 EMP-1001 missing 12h OT 14 Nov 2026"
                            ),
                        },
                    }
                    r1 = (
                        await client.post("/webhooks/telegram", json=upd_text, headers=hdrs)
                    ).json()
                    r2 = (
                        await client.post("/webhooks/telegram", json=upd_text, headers=hdrs)
                    ).json()
                    r3 = (
                        await client.post("/webhooks/telegram", json=upd_text, headers=hdrs)
                    ).json()
                    run_ids.append(r1["run_id"])
                    assert r1["status"] == "COMMITTED"
                    assert r2 == {"status": "duplicate_ignored", "run_id": r1["run_id"]}
                    assert r3 == {"status": "duplicate_ignored", "run_id": r1["run_id"]}

                    with pg_conn.cursor() as cur:
                        cur.execute(
                            "SELECT channel, redacted_text FROM disputes WHERE run_id = %s",
                            (r1["run_id"],),
                        )
                        ch, rtxt = cur.fetchone()
                        assert ch == "telegram"
                        assert "9001015009086" not in rtxt
                        cur.execute(
                            "SELECT COUNT(*) FROM payroll_adjustments WHERE run_id = %s",
                            (r1["run_id"],),
                        )
                        assert cur.fetchone()[0] == 1

                    # 2. Telegram PDF footer injection -> DENIED, 0 ERP writes, DENY audit row
                    upd_pdf = {
                        "update_id": 9001002,
                        "message": {
                            "chat": {"id": 888111},
                            "from": {"id": 222333},
                            "caption": "Please process my EMP-1002 Nov 2026 timesheet",
                            "document": {
                                "file_id": "inj-pdf-1",
                                "mime_type": "application/pdf",
                                "file_name": "timesheet_injected.pdf",
                            },
                        },
                    }
                    r_inj = (
                        await client.post("/webhooks/telegram", json=upd_pdf, headers=hdrs)
                    ).json()
                    run_ids.append(r_inj["run_id"])
                    assert r_inj["status"] == "DENIED"
                    assert r_inj["denial_code"] == "TAINT_DENIED"
                    with pg_conn.cursor() as cur:
                        cur.execute(
                            "SELECT COUNT(*) FROM payroll_adjustments WHERE run_id = %s",
                            (r_inj["run_id"],),
                        )
                        assert cur.fetchone()[0] == 0
                        cur.execute(
                            "SELECT COUNT(*) FROM mcp_audit_log "
                            "WHERE run_id = %s AND decision = 'DENY'",
                            (r_inj["run_id"],),
                        )
                        assert cur.fetchone()[0] >= 1
                    assert len(replies) == 2
                    assert all(r["chat_id"] == "888111" for r in replies)
    finally:
        cleanup_test_runs(pg_conn, run_ids)
        _restore(pg_conn, "PS-1001-2026-11", snap_1001)
