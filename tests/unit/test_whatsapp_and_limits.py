import asyncio
import hashlib
import hmac
import json

import httpx
from fastapi import FastAPI

from backend.app import AppSettings, create_app
from backend.app.limits import make_concurrency_dependency
from backend.app.whatsapp import verify_meta_signature
from backend.orchestration import (
    DisputeExtractor,
    InMemoryDisputeStore,
    InMemoryHITLStore,
    OrchestratorDeps,
)
from backend.privacy import InMemoryPIIVaultStore, derive_fernet_key
from mcp_server.policy import CapabilityPolicyProxy
from mcp_server.stores import (
    InMemoryAuditStore,
    InMemoryEngineCalcStore,
    InMemoryHREscalationStore,
    InMemoryNonceStore,
)
from mcp_server.tokens import generate_ed25519_keypair, load_public_key


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


class _NullERP:
    def get_employee_owner(self, employee_id: str) -> str | None:
        return None

    def get_payslip(self, tenant_id: str, employee_id: str, pay_period: str) -> dict:
        raise RuntimeError("unused")

    def get_shifts(self, *args) -> list:
        return []

    def create_adjustment(self, **kwargs) -> tuple[int, dict]:
        raise RuntimeError("unused")


class _NullRetriever:
    def search(self, *args, **kwargs) -> list:
        return []


def _test_app(
    *,
    max_json: int = 65536,
    max_upload: int = 10485760,
    max_conc: int = 20,
) -> tuple[FastAPI, AppSettings]:
    priv_b64, pub_b64 = generate_ed25519_keypair()
    settings = AppSettings(
        whatsapp_app_secret="meta-secret-123",
        whatsapp_verify_token="verify-tok-123",
        mcp_caller_token_secret="mcp-unit-secret",
        manager_auth_secret="mgr-unit-secret",
        pii_vault_secret="vault-unit-secret",
        hitl_private_key_b64=priv_b64,
        hitl_public_key_b64=pub_b64,
        max_json_body_bytes=max_json,
        max_upload_bytes=max_upload,
        intake_max_concurrency=max_conc,
    )
    calcs = InMemoryEngineCalcStore()
    proxy = CapabilityPolicyProxy(
        audit_store=InMemoryAuditStore(),
        nonce_store=InMemoryNonceStore(),
        calc_store=calcs,
        erp_client=_NullERP(),
        retriever=_NullRetriever(),
        hr_store=InMemoryHREscalationStore(),
        hitl_public_key=load_public_key(pub_b64),
        caller_token_secret=settings.mcp_caller_token_secret,
    )
    deps = OrchestratorDeps(
        extractor=DisputeExtractor(),
        mcp_proxy=proxy,
        calc_store=calcs,
        hitl_store=InMemoryHITLStore(),
        dispute_store=InMemoryDisputeStore(),
        caller_token_secret=settings.mcp_caller_token_secret,
    )
    vault = InMemoryPIIVaultStore(derive_fernet_key(settings.pii_vault_secret))
    from langgraph.checkpoint.memory import InMemorySaver

    app = create_app(
        settings=settings,
        orchestrator_deps=deps,
        vault_store=vault,
        checkpointer=InMemorySaver(),
    )
    return app, settings


async def test_whatsapp_verification_hmac_and_body_limits() -> None:
    app, settings = _test_app(max_json=1024, max_upload=2048)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
            # GET verification challenge
            r_ok = await client.get(
                "/webhooks/whatsapp",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": settings.whatsapp_verify_token,
                    "hub.challenge": "998877",
                },
            )
            assert r_ok.status_code == 200
            assert r_ok.text == "998877"

            r_bad = await client.get(
                "/webhooks/whatsapp",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": "wrong",
                    "hub.challenge": "998877",
                },
            )
            assert r_bad.status_code == 403

            # POST missing / bad HMAC -> 403
            payload = json.dumps({"entry": []}).encode("utf-8")
            assert (await client.post("/webhooks/whatsapp", content=payload)).status_code == 403
            assert (
                await client.post(
                    "/webhooks/whatsapp",
                    content=payload,
                    headers={"X-Hub-Signature-256": "sha256=deadbeef"},
                )
            ).status_code == 403

            # Valid HMAC accepted
            r_valid = await client.post(
                "/webhooks/whatsapp",
                content=payload,
                headers={"X-Hub-Signature-256": _sign(payload, settings.whatsapp_app_secret)},
            )
            assert r_valid.status_code == 200

            # Body limit 413
            big_body = b'{"x":"' + b"a" * 2000 + b'"}'
            r_big = await client.post(
                "/webhooks/whatsapp",
                content=big_body,
                headers={"X-Hub-Signature-256": _sign(big_body, settings.whatsapp_app_secret)},
            )
            assert r_big.status_code == 413

            # Multipart upload limit 413
            r_up = await client.post(
                "/api/v1/simulator/disputes",
                data={"tenant_id": "tenant_logistics_za", "message_text": "hi"},
                files={"file": ("big.bin", b"x" * 3000, "application/octet-stream")},
            )
            assert r_up.status_code == 413


async def test_meta_signature_fail_closed() -> None:
    assert verify_meta_signature(b"{}", None, "secret") is False
    assert verify_meta_signature(b"{}", "sha256=abc", "") is False


async def test_concurrency_dependency_returns_429_on_breach() -> None:
    test_app = FastAPI()
    guard = make_concurrency_dependency(1)
    started = asyncio.Event()
    release = asyncio.Event()

    @test_app.get("/slow", dependencies=[guard])
    async def slow() -> dict[str, str]:
        started.set()
        await release.wait()
        return {"ok": "true"}

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
        t1 = asyncio.create_task(client.get("/slow"))
        await started.wait()
        r2 = await client.get("/slow")
        assert r2.status_code == 429
        release.set()
        assert (await t1).status_code == 200


async def test_telegram_secret_parser_client_and_webhook_limits() -> None:
    from backend.app.telegram import (
        TelegramClient,
        parse_telegram_update,
        verify_telegram_secret,
    )

    assert verify_telegram_secret(None, "tg-secret") is False
    assert verify_telegram_secret("wrong", "tg-secret") is False
    assert verify_telegram_secret("tg-secret", "") is False
    assert verify_telegram_secret("tg-secret", "tg-secret") is True

    # Parse text, PDF document, and largest photo
    t_msg = parse_telegram_update(
        {
            "update_id": 101,
            "message": {
                "chat": {"id": 555},
                "from": {"id": 777},
                "text": "EMP-1001 missing 12h OT 14 Nov 2026",
            },
        }
    )
    assert t_msg is not None
    assert t_msg.message_id == "tg:101"
    assert t_msg.chat_id == "555"

    d_msg = parse_telegram_update(
        {
            "update_id": 102,
            "message": {
                "chat": {"id": 555},
                "caption": "timesheet",
                "document": {
                    "file_id": "doc-1",
                    "mime_type": "application/pdf",
                    "file_name": "nov.pdf",
                },
            },
        }
    )
    assert d_msg is not None and d_msg.file_id == "doc-1" and d_msg.filename == "nov.pdf"

    p_msg = parse_telegram_update(
        {
            "update_id": 103,
            "message": {
                "chat": {"id": 555},
                "caption": "photo proof",
                "photo": [{"file_id": "small"}, {"file_id": "large"}],
            },
        }
    )
    assert p_msg is not None and p_msg.file_id == "large" and p_msg.mime_type == "image/jpeg"

    # Mock TelegramClient send_text + fetch_file
    sent_calls: list[dict] = []

    def tg_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/sendMessage"):
            sent_calls.append(json.loads(req.content.decode("utf-8")))
            return httpx.Response(200, json={"ok": True})
        if req.url.path.endswith("/getFile"):
            return httpx.Response(
                200,
                json={"ok": True, "result": {"file_path": "docs/a.pdf", "file_size": 5}},
            )
        return httpx.Response(200, content=b"hello")

    tg_client = TelegramClient(bot_token="bot-tok", transport=httpx.MockTransport(tg_handler))
    assert (await tg_client.fetch_file("doc-1")) == b"hello"

    priv_b64, pub_b64 = generate_ed25519_keypair()
    settings = AppSettings(
        telegram_bot_token="bot-tok",
        telegram_webhook_secret="tg-secret-ok",
        mcp_caller_token_secret="mcp-unit-secret",
        manager_auth_secret="mgr-unit-secret",
        pii_vault_secret="vault-unit-secret",
        hitl_private_key_b64=priv_b64,
        hitl_public_key_b64=pub_b64,
        max_json_body_bytes=1024,
    )
    calcs = InMemoryEngineCalcStore()
    proxy = CapabilityPolicyProxy(
        audit_store=InMemoryAuditStore(),
        nonce_store=InMemoryNonceStore(),
        calc_store=calcs,
        erp_client=_NullERP(),
        retriever=_NullRetriever(),
        hr_store=InMemoryHREscalationStore(),
        hitl_public_key=load_public_key(pub_b64),
        caller_token_secret=settings.mcp_caller_token_secret,
    )
    deps = OrchestratorDeps(
        extractor=DisputeExtractor(),
        mcp_proxy=proxy,
        calc_store=calcs,
        hitl_store=InMemoryHITLStore(),
        dispute_store=InMemoryDisputeStore(),
        caller_token_secret=settings.mcp_caller_token_secret,
    )
    from langgraph.checkpoint.memory import InMemorySaver

    app = create_app(
        settings=settings,
        orchestrator_deps=deps,
        vault_store=InMemoryPIIVaultStore(derive_fernet_key(settings.pii_vault_secret)),
        checkpointer=InMemorySaver(),
        telegram_client=tg_client,
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api") as client:
            h = (await client.get("/health")).json()
            assert h["telegram_channel"] == "configured"

            start_body = json.dumps(
                {
                    "update_id": 1,
                    "message": {"chat": {"id": 42}, "text": "/start"},
                }
            ).encode("utf-8")
            assert (await client.post("/webhooks/telegram", content=start_body)).status_code == 403
            r_ok = await client.post(
                "/webhooks/telegram",
                content=start_body,
                headers={"X-Telegram-Bot-Api-Secret-Token": "tg-secret-ok"},
            )
            assert r_ok.status_code == 200
            assert r_ok.json()["status"] == "help_sent"
            assert sent_calls and sent_calls[0]["chat_id"] == "42"

            big_body = b'{"x":"' + b"a" * 2000 + b'"}'
            r_big = await client.post(
                "/webhooks/telegram",
                content=big_body,
                headers={"X-Telegram-Bot-Api-Secret-Token": "tg-secret-ok"},
            )
            assert r_big.status_code == 413
