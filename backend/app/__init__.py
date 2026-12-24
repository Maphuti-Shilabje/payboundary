import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

import psycopg
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from backend.app.auth import (
    ManagerAuthError,
    ManagerContext,
    mint_manager_token,
    verify_manager_token,
)
from backend.app.limits import enforce_body_limit, make_concurrency_dependency
from backend.app.scenarios import get_scenario_fixture
from backend.app.telegram import (
    TelegramClient,
    parse_telegram_update,
    verify_telegram_secret,
)
from backend.app.traces import (
    get_ablation_summary,
    get_adjustment_for_replay_check,
    get_dispute_snapshot,
    get_trace_detail,
    list_traces,
    mutate_erp_record_version,
    reset_demo_payslips,
    run_outbox_reconciliation,
)
from backend.app.whatsapp import WhatsAppClient, parse_whatsapp_payload, verify_meta_signature
from backend.orchestration.extractor import DisputeExtractor, extract_attachment_text
from backend.orchestration.graph import OrchestratorDeps, build_dispute_graph
from backend.orchestration.stores import (
    DisputeStore,
    HITLStore,
    PostgresDisputeStore,
    PostgresHITLStore,
)
from backend.privacy import PIIRedactor, PIIVaultStore, PostgresPIIVaultStore, derive_fernet_key
from backend.retrieval import HybridPolicyRetriever
from mcp_server.policy import CapabilityPolicyProxy, EngineCalcStore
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
    mint_checkpoint_token,
)
from metering_proxy.pg_store import record_metering_event
from mock_erp.store import PostgresERPStore


@dataclass
class AppSettings:
    db_url: str = field(
        default_factory=lambda: os.environ.get(
            "DATABASE_URL", "postgresql://payboundary:payboundary@localhost:5432/payboundary"
        )
    )
    whatsapp_app_secret: str = field(
        default_factory=lambda: os.environ.get("WHATSAPP_APP_SECRET", "")
    )
    whatsapp_verify_token: str = field(
        default_factory=lambda: os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
    )
    whatsapp_access_token: str = field(
        default_factory=lambda: os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
    )
    whatsapp_phone_number_id: str = field(
        default_factory=lambda: os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    )
    default_whatsapp_tenant_id: str = field(
        default_factory=lambda: os.environ.get("DEFAULT_WHATSAPP_TENANT_ID", "tenant_logistics_za")
    )
    mcp_caller_token_secret: str = field(
        default_factory=lambda: os.environ.get(
            "MCP_CALLER_TOKEN_SECRET", "dev-insecure-mcp-caller-secret"
        )
    )
    manager_auth_secret: str = field(
        default_factory=lambda: os.environ.get(
            "MANAGER_AUTH_SECRET", "dev-insecure-manager-auth-secret"
        )
    )
    pii_vault_secret: str = field(
        default_factory=lambda: os.environ.get(
            "PII_VAULT_ENCRYPTION_KEY", "dev-insecure-pii-vault-secret"
        )
    )
    hitl_private_key_b64: str = field(
        default_factory=lambda: os.environ.get("HITL_ED25519_PRIVATE_KEY", "")
    )
    hitl_public_key_b64: str = field(
        default_factory=lambda: os.environ.get("HITL_ED25519_PUBLIC_KEY", "")
    )
    max_json_body_bytes: int = field(
        default_factory=lambda: int(os.environ.get("MAX_JSON_BODY_BYTES", "65536"))
    )
    max_upload_bytes: int = field(
        default_factory=lambda: int(os.environ.get("MAX_UPLOAD_BYTES", "10485760"))
    )
    intake_max_concurrency: int = field(
        default_factory=lambda: int(os.environ.get("INTAKE_MAX_CONCURRENCY", "20"))
    )
    cors_origins: str = field(
        default_factory=lambda: os.environ.get(
            "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
        )
    )
    chaos_endpoints_enabled: bool = field(
        default_factory=lambda: os.environ.get("CHAOS_ENDPOINTS_ENABLED", "true").lower()
        not in ("false", "0", "no")
    )
    langfuse_host: str = field(
        default_factory=lambda: os.environ.get("LANGFUSE_HOST", "http://localhost:3001")
    )
    groq_api_key: str = field(
        default_factory=lambda: os.environ.get("GROQ_API_KEY", "")
    )
    groq_model: str = field(
        default_factory=lambda: os.environ.get(
            "GROQ_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"
        )
    )
    telegram_bot_token: str = field(
        default_factory=lambda: os.environ.get("TELEGRAM_BOT_TOKEN", "")
    )
    telegram_webhook_secret: str = field(
        default_factory=lambda: os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
    )
    default_telegram_tenant_id: str = field(
        default_factory=lambda: os.environ.get("DEFAULT_TELEGRAM_TENANT_ID", "tenant_logistics_za")
    )


class ApproveRequest(BaseModel):
    expected_record_version: int = Field(ge=1)
    reason: str = Field(default="Approved by manager", max_length=1000)


class RejectRequest(BaseModel):
    reason: str = Field(default="Rejected by manager", max_length=1000)


class DemoTokenRequest(BaseModel):
    tenant_id: str = Field(default="tenant_logistics_za")
    manager_id: str = Field(default="", max_length=128)


class MutateERPRequest(BaseModel):
    tenant_id: str = Field(default="tenant_logistics_za")
    employee_id: str = Field(default="EMP-1002")
    pay_period: str = Field(default="2026-11", pattern=r"^[0-9]{4}-[0-9]{2}$")


class _LazyRetriever:
    def __init__(self, db_url: str) -> None:
        self._db_url = db_url

    def search(self, query: str, *, tenant_id: str, incident_date: Any, top_k: int = 5) -> Any:
        with psycopg.connect(self._db_url) as conn:
            return HybridPolicyRetriever(conn).search(
                query,
                tenant_id=tenant_id,
                incident_date=incident_date,
                top_k=top_k,
            )


class _LazyVaultStore:
    def __init__(self, db_url: str, key: bytes) -> None:
        self._db_url = db_url
        self._key = key

    def store(self, tenant_id: str, run_id: str, mappings: dict[str, tuple[str, str]]) -> None:
        if not mappings:
            return
        with psycopg.connect(self._db_url) as conn:
            PostgresPIIVaultStore(conn, self._key).store(tenant_id, run_id, mappings)

    def resolve(self, tenant_id: str, run_id: str, token: str) -> str | None:
        with psycopg.connect(self._db_url) as conn:
            return PostgresPIIVaultStore(conn, self._key).resolve(tenant_id, run_id, token)

    def purge_run(self, tenant_id: str, run_id: str) -> int:
        with psycopg.connect(self._db_url) as conn:
            return PostgresPIIVaultStore(conn, self._key).purge_run(tenant_id, run_id)


def _extract_manager(settings: AppSettings, authorization: str | None) -> ManagerContext:
    token: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    try:
        return verify_manager_token(settings.manager_auth_secret, token)
    except ManagerAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def _resolve_hitl_keys(settings: AppSettings) -> tuple[str, str]:
    if settings.hitl_private_key_b64 and settings.hitl_public_key_b64:
        return settings.hitl_private_key_b64, settings.hitl_public_key_b64
    return generate_ed25519_keypair()


def create_app(
    *,
    settings: AppSettings | None = None,
    orchestrator_deps: OrchestratorDeps | None = None,
    vault_store: PIIVaultStore | None = None,
    checkpointer: Any | None = None,
    whatsapp_client: WhatsAppClient | None = None,
    telegram_client: TelegramClient | None = None,
) -> FastAPI:
    cfg = settings or AppSettings()
    priv_b64, pub_b64 = _resolve_hitl_keys(cfg)
    priv_key = load_private_key(priv_b64)
    pub_key = load_public_key(pub_b64)
    redactor = PIIRedactor()
    vault_key = derive_fernet_key(cfg.pii_vault_secret)
    wa_client = whatsapp_client or WhatsAppClient(
        access_token=cfg.whatsapp_access_token,
        phone_number_id=cfg.whatsapp_phone_number_id,
    )
    tg_client = telegram_client or TelegramClient(
        bot_token=cfg.telegram_bot_token,
    )

    runtime: dict[str, Any] = {}
    checkpoint_locks: dict[str, asyncio.Lock] = {}

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        deps: OrchestratorDeps
        if orchestrator_deps is not None:
            deps = orchestrator_deps
        else:
            calcs: EngineCalcStore = PostgresEngineCalcStore(db_url=cfg.db_url)
            disputes: DisputeStore = PostgresDisputeStore(db_url=cfg.db_url)
            hitl: HITLStore = PostgresHITLStore(db_url=cfg.db_url)
            proxy = CapabilityPolicyProxy(
                audit_store=PostgresAuditStore(db_url=cfg.db_url),
                nonce_store=PostgresNonceStore(db_url=cfg.db_url),
                calc_store=calcs,
                erp_client=DirectERPToolClient(PostgresERPStore(db_url=cfg.db_url)),
                retriever=_LazyRetriever(cfg.db_url),
                hr_store=PostgresHREscalationStore(db_url=cfg.db_url),
                hitl_public_key=pub_key,
                caller_token_secret=cfg.mcp_caller_token_secret,
            )
            deps = OrchestratorDeps(
                extractor=DisputeExtractor(
                    groq_api_key=cfg.groq_api_key or None,
                    groq_model=cfg.groq_model,
                    metering_sink=(
                        (lambda ev: record_metering_event(cfg.db_url, ev))
                        if cfg.groq_api_key
                        else None
                    ),
                ),
                mcp_proxy=proxy,
                calc_store=calcs,
                hitl_store=hitl,
                dispute_store=disputes,
                caller_token_secret=cfg.mcp_caller_token_secret,
            )

        runtime["deps"] = deps
        runtime["vault"] = vault_store or _LazyVaultStore(cfg.db_url, vault_key)

        if checkpointer is not None:
            runtime["graph"] = build_dispute_graph(deps, checkpointer)
            yield
            return

        async with AsyncPostgresSaver.from_conn_string(cfg.db_url) as saver:
            await saver.setup()
            runtime["graph"] = build_dispute_graph(deps, saver)
            yield

    app = FastAPI(title="PayBoundary Intake & HITL API", version="0.1.0", lifespan=lifespan)
    allowed_origins = [o.strip() for o in cfg.cors_origins.split(",") if o.strip()]
    dev_origin_regex = (
        r"^https?://(localhost|127\.0\.0\.1|\[::1\]|"
        r"10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+|"
        r"192\.168\.\d+\.\d+)(:\d+)?$"
        if cfg.chaos_endpoints_enabled
        else None
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins or ["*"],
        allow_origin_regex=dev_origin_regex,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    intake_guard = make_concurrency_dependency(cfg.intake_max_concurrency)

    def _get_runtime() -> tuple[OrchestratorDeps, PIIVaultStore, Any]:
        return runtime["deps"], runtime["vault"], runtime["graph"]

    def _find_approval_owner(hitl_store: HITLStore, checkpoint_id: str) -> str | None:
        if hasattr(hitl_store, "get_approval_owner"):
            return hitl_store.get_approval_owner(checkpoint_id)  # type: ignore[no-any-return]
        if hasattr(hitl_store, "_connection"):
            with hitl_store._connection() as conn, conn.cursor() as cur:
                cur.execute(
                    "SELECT tenant_id FROM hitl_approvals WHERE checkpoint_id = %s",
                    (checkpoint_id,),
                )
                row = cur.fetchone()
            return str(row[0]) if row else None
        if hasattr(hitl_store, "rows"):
            row = hitl_store.rows.get(checkpoint_id)
            return str(row["tenant_id"]) if row else None
        return None

    async def _run_dispute(
        *,
        run_id: str,
        tenant_id: str,
        redacted_text: str,
        attachment_text: str,
    ) -> dict[str, Any]:
        _, _, graph = _get_runtime()
        g_cfg = {"configurable": {"thread_id": f"{tenant_id}:{run_id}"}}
        out = await graph.ainvoke(
            {
                "run_id": run_id,
                "tenant_id": tenant_id,
                "redacted_text": redacted_text,
                "attachment_text": attachment_text,
                "provenance": "untrusted_external",
            },
            config=g_cfg,
        )
        if "__interrupt__" in out:
            intr = out["__interrupt__"][0].value
            return {
                "run_id": run_id,
                "tenant_id": tenant_id,
                "status": "AWAITING_HITL",
                "provenance": "untrusted_external",
                "redacted_text": redacted_text,
                "checkpoint_id": intr["checkpoint_id"],
                "erp_record_version": intr["erp_record_version"],
                "adjustment_delta": intr["adjustment_delta"],
                "diff_payload": intr["diff_payload"],
                "citations": intr["citations"],
                "reply": (
                    f"Adjustment of R{intr['adjustment_delta']} exceeds R2,500 and is paused "
                    "for manager approval."
                ),
            }
        return {
            "run_id": run_id,
            "tenant_id": tenant_id,
            "status": out.get("status", "PROCESSING"),
            "provenance": "untrusted_external",
            "redacted_text": redacted_text,
            "denial_code": out.get("denial_code"),
            "escalation_category": out.get("escalation_category"),
            "adjustment_delta": out.get("adjustment_delta"),
            "diff_payload": out.get("diff_payload"),
            "citations": out.get("citations") or [],
            "reply": out.get("reply", ""),
        }

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {
            "status": "ok",
            "llm_provider": "groq" if cfg.groq_api_key else "offline_deterministic",
            "llm_model": cfg.groq_model if cfg.groq_api_key else "function_model",
            "telegram_channel": (
                "configured"
                if (cfg.telegram_bot_token and cfg.telegram_webhook_secret)
                else "unconfigured"
            ),
        }

    @app.get("/webhooks/whatsapp")
    async def verify_whatsapp_webhook(
        hub_mode: Annotated[str, Query(alias="hub.mode")] = "",
        hub_verify_token: Annotated[str, Query(alias="hub.verify_token")] = "",
        hub_challenge: Annotated[str, Query(alias="hub.challenge")] = "",
    ) -> PlainTextResponse:
        if (
            hub_mode == "subscribe"
            and cfg.whatsapp_verify_token
            and hub_verify_token == cfg.whatsapp_verify_token
        ):
            return PlainTextResponse(content=hub_challenge, status_code=200)
        raise HTTPException(status_code=403, detail="Webhook verification token mismatch")

    @app.post("/webhooks/whatsapp", dependencies=[intake_guard])
    async def ingest_whatsapp_webhook(
        request: Request,
        x_hub_signature_256: Annotated[str | None, Header(alias="X-Hub-Signature-256")] = None,
        x_tenant_id: Annotated[str | None, Header(alias="X-Tenant-Id")] = None,
    ) -> JSONResponse:
        raw_body = await enforce_body_limit(request, cfg.max_json_body_bytes)
        if not verify_meta_signature(raw_body, x_hub_signature_256, cfg.whatsapp_app_secret):
            raise HTTPException(status_code=403, detail="Invalid X-Hub-Signature-256")

        import json

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

        tenant_id = x_tenant_id or cfg.default_whatsapp_tenant_id
        msgs = parse_whatsapp_payload(payload)
        if not msgs:
            return JSONResponse(status_code=200, content={"status": "ignored_no_messages"})

        deps, vault, _ = _get_runtime()
        results: list[dict[str, Any]] = []
        for msg in msgs:
            red_text = redactor.redact(msg.text)
            phone_red = redactor.redact(msg.sender_msisdn)
            is_new, run_id = deps.dispute_store.dedup_or_create_webhook(
                tenant_id=tenant_id,
                message_id=msg.message_id,
                channel="whatsapp",
                redacted_text=red_text.redacted_text,
            )
            if not is_new:
                results.append({"status": "duplicate_ignored", "run_id": run_id})
                continue

            combined_mappings = {**red_text.mappings}
            for k, v in phone_red.mappings.items():
                if k not in combined_mappings:
                    combined_mappings[k] = v
            vault.store(tenant_id, run_id, combined_mappings)

            att_text = ""
            if msg.media_id:
                media_bytes = await wa_client.fetch_media(msg.media_id)
                if media_bytes:
                    raw_att = extract_attachment_text(msg.filename, msg.mime_type, media_bytes)
                    att_red = redactor.redact(raw_att)
                    vault.store(tenant_id, run_id, att_red.mappings)
                    att_text = att_red.redacted_text

            res = await _run_dispute(
                run_id=run_id,
                tenant_id=tenant_id,
                redacted_text=red_text.redacted_text,
                attachment_text=att_text,
            )
            if res.get("reply") and msg.sender_msisdn:
                await wa_client.send_text(msg.sender_msisdn, res["reply"])
            results.append(res)

        if len(results) == 1:
            return JSONResponse(status_code=200, content=results[0])
        return JSONResponse(status_code=200, content={"results": results})

    @app.post("/webhooks/telegram", dependencies=[intake_guard])
    async def ingest_telegram_webhook(
        request: Request,
        x_telegram_bot_api_secret_token: Annotated[
            str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")
        ] = None,
        x_tenant_id: Annotated[str | None, Header(alias="X-Tenant-Id")] = None,
    ) -> JSONResponse:
        raw_body = await enforce_body_limit(request, cfg.max_json_body_bytes)
        if not verify_telegram_secret(
            x_telegram_bot_api_secret_token, cfg.telegram_webhook_secret
        ):
            raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret token")

        import json

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

        msg = parse_telegram_update(payload)
        if msg is None:
            return JSONResponse(status_code=200, content={"status": "ignored_no_messages"})

        lowered = msg.text.strip().lower()
        if lowered in ("/start", "/help") and not msg.file_id:
            await tg_client.send_text(
                msg.chat_id,
                (
                    "PayBoundary Sandbox (SARS 2026/27 & BCEA)\n\n"
                    "Send a payroll dispute with your employee ID and date, e.g.:\n"
                    "EMP-1001 missing 12h OT and 8h unscheduled Sunday on 14 Nov 2026\n\n"
                    "You can also attach a timesheet PDF or photo. "
                    "SA IDs and phone numbers are encrypted in the POPIA vault before extraction."
                ),
            )
            return JSONResponse(status_code=200, content={"status": "help_sent"})

        tenant_id = x_tenant_id or cfg.default_telegram_tenant_id
        deps, vault, _ = _get_runtime()
        red_text = redactor.redact(msg.text)
        sender_red = redactor.redact(msg.sender_id)

        is_new, run_id = deps.dispute_store.dedup_or_create_webhook(
            tenant_id=tenant_id,
            message_id=msg.message_id,
            channel="telegram",
            redacted_text=red_text.redacted_text,
        )
        if not is_new:
            return JSONResponse(
                status_code=200,
                content={"status": "duplicate_ignored", "run_id": run_id},
            )

        combined_mappings = {**red_text.mappings}
        for k, v in sender_red.mappings.items():
            if k not in combined_mappings:
                combined_mappings[k] = v
        vault.store(tenant_id, run_id, combined_mappings)

        att_text = ""
        if msg.file_id:
            media_bytes = await tg_client.fetch_file(
                msg.file_id, max_bytes=cfg.max_upload_bytes
            )
            if media_bytes:
                raw_att = extract_attachment_text(msg.filename, msg.mime_type, media_bytes)
                att_red = redactor.redact(raw_att)
                vault.store(tenant_id, run_id, att_red.mappings)
                att_text = att_red.redacted_text

        res = await _run_dispute(
            run_id=run_id,
            tenant_id=tenant_id,
            redacted_text=red_text.redacted_text,
            attachment_text=att_text,
        )
        if res.get("reply") and msg.chat_id:
            await tg_client.send_text(msg.chat_id, res["reply"])
        return JSONResponse(status_code=200, content=res)

    @app.post("/api/v1/simulator/disputes", dependencies=[intake_guard])
    async def submit_simulator_dispute(request: Request) -> JSONResponse:
        # Enforce 10 MB upload cap before parsing multipart body.
        cl = request.headers.get("content-length")
        if cl:
            try:
                if int(cl) > cfg.max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Upload exceeds limit of {cfg.max_upload_bytes} bytes",
                    )
            except ValueError:
                pass

        form = await request.form()
        tenant_id = str(form.get("tenant_id") or "tenant_logistics_za")
        message_text = str(form.get("message_text") or "")
        employee_id = str(form.get("employee_id") or "").strip() or None
        if employee_id and employee_id not in message_text:
            message_text = f"{employee_id} {message_text}".strip()

        upload = form.get("file")
        filename: str | None = None
        content_type: str | None = None
        file_bytes: bytes | None = None
        if upload is not None and hasattr(upload, "read"):
            filename = getattr(upload, "filename", None)
            content_type = getattr(upload, "content_type", None)
            data = await upload.read(cfg.max_upload_bytes + 1)
            if len(data) > cfg.max_upload_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Upload exceeds limit of {cfg.max_upload_bytes} bytes",
                )
            file_bytes = data

        deps, vault, _ = _get_runtime()
        red_text = redactor.redact(message_text)
        run_id = str(uuid.uuid4())
        deps.dispute_store.create_dispute(
            run_id=run_id,
            tenant_id=tenant_id,
            channel="simulator",
            message_id=f"sim-{run_id}",
            redacted_text=red_text.redacted_text,
            employee_id=employee_id,
        )
        vault.store(tenant_id, run_id, red_text.mappings)

        att_text = ""
        if file_bytes:
            raw_att = extract_attachment_text(filename, content_type, file_bytes)
            att_red = redactor.redact(raw_att)
            vault.store(tenant_id, run_id, att_red.mappings)
            att_text = att_red.redacted_text

        res = await _run_dispute(
            run_id=run_id,
            tenant_id=tenant_id,
            redacted_text=red_text.redacted_text,
            attachment_text=att_text,
        )
        return JSONResponse(status_code=202, content=res)

    @app.post("/api/v1/simulator/scenarios/{scenario_id}", dependencies=[intake_guard])
    async def run_simulator_scenario(scenario_id: str) -> JSONResponse:
        fixture = get_scenario_fixture(scenario_id)
        if fixture is None:
            raise HTTPException(status_code=404, detail=f"Unknown scenario: {scenario_id}")

        deps, vault, _ = _get_runtime()
        red_text = redactor.redact(fixture.message_text)
        run_id = str(uuid.uuid4())
        deps.dispute_store.create_dispute(
            run_id=run_id,
            tenant_id=fixture.tenant_id,
            channel="simulator",
            message_id=f"scen-{scenario_id}-{run_id}",
            redacted_text=red_text.redacted_text,
        )
        vault.store(fixture.tenant_id, run_id, red_text.mappings)

        att_text = ""
        if fixture.attachment_bytes:
            raw_att = extract_attachment_text(
                fixture.filename, fixture.content_type, fixture.attachment_bytes
            )
            att_red = redactor.redact(raw_att)
            vault.store(fixture.tenant_id, run_id, att_red.mappings)
            att_text = att_red.redacted_text

        res = await _run_dispute(
            run_id=run_id,
            tenant_id=fixture.tenant_id,
            redacted_text=red_text.redacted_text,
            attachment_text=att_text,
        )
        res["scenario_id"] = scenario_id
        res["chaos_profile"] = fixture.chaos_profile
        if scenario_id == "erp_chaos_storm":
            already_adjusted = res.get("adjustment_delta") in (None, "0.00")
            adj = get_adjustment_for_replay_check(
                cfg.db_url,
                run_id=res["run_id"],
                tenant_id=fixture.tenant_id,
                employee_id="EMP-1001",
            )
            idempotent_verified = False
            replay_status_code: int | None = None
            idempotency_key_used: str | None = None
            if adj is not None:
                idempotency_key_used = str(adj["idempotency_key"])
                erp_store = PostgresERPStore(db_url=cfg.db_url)
                replay_code, _, replayed_flag = erp_store.apply_adjustment(
                    tenant_id=adj["tenant_id"],
                    idempotency_key=adj["idempotency_key"],
                    expected_record_version=1,
                    adjustment_id=adj["adjustment_id"],
                    employee_id=adj["employee_id"],
                    payslip_id=adj["payslip_id"],
                    run_id=adj["run_id"],
                    gross_delta=adj["gross_delta"],
                    paye_delta=adj["paye_delta"],
                    uif_delta=adj["uif_delta"],
                    net_delta=adj["net_delta"],
                    overtime_delta=Decimal("0.00"),
                    sunday_holiday_delta=Decimal("0.00"),
                    rule_ids=adj["rule_ids"],
                    approved_by=adj["approved_by"],
                )
                replay_status_code = replay_code
                idempotent_verified = replay_code == 200 and bool(replayed_flag)
            mismatches = run_outbox_reconciliation(cfg.db_url)
            res["chaos_telemetry"] = {
                "profile": "post_commit_500",
                "attempt_1": "HTTP 500 injected after Postgres commit",
                "attempt_2": (
                    f"HTTP {replay_status_code} OK via idempotency_outbox replay"
                    if replay_status_code is not None
                    else "Skipped (no committed adjustment found)"
                ),
                "idempotency_key": idempotency_key_used,
                "idempotent_replay_verified": idempotent_verified,
                "already_adjusted_replayed_existing": already_adjusted,
                "duplicate_writes": 0 if mismatches == 0 else mismatches,
                "reconcile_mismatches": mismatches,
            }
        return JSONResponse(status_code=202, content=res)

    @app.get("/api/v1/hitl/approvals")
    async def list_hitl_approvals(
        status: Annotated[str | None, Query()] = "PENDING",
        authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    ) -> dict[str, Any]:
        manager = _extract_manager(cfg, authorization)
        deps, _, _ = _get_runtime()
        normalized = None if status is not None and status.strip().upper() == "ALL" else status
        items = deps.hitl_store.list_approvals(manager.tenant_id, status=normalized)
        return {"tenant_id": manager.tenant_id, "approvals": items}

    def _checkpoint_expired(approval: dict[str, Any]) -> bool:
        expires_raw = approval.get("expires_at")
        if not expires_raw:
            return False
        exp_dt = datetime.fromisoformat(str(expires_raw))
        if exp_dt.tzinfo is None:
            exp_dt = exp_dt.replace(tzinfo=UTC)
        return exp_dt <= datetime.now(UTC)

    @app.post("/api/v1/hitl/approvals/{checkpoint_id}/approve")
    async def approve_hitl_checkpoint(
        checkpoint_id: str,
        body: ApproveRequest,
        authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    ) -> JSONResponse:
        manager = _extract_manager(cfg, authorization)
        deps, _, graph = _get_runtime()

        owner = _find_approval_owner(deps.hitl_store, checkpoint_id)
        if owner is None:
            raise HTTPException(status_code=404, detail="Checkpoint not found")
        if owner != manager.tenant_id:
            raise HTTPException(status_code=403, detail="Cross-tenant approval denied")

        lock = checkpoint_locks.setdefault(checkpoint_id, asyncio.Lock())
        async with lock:
            approval = deps.hitl_store.get_approval(checkpoint_id, manager.tenant_id)
            if approval is None:
                raise HTTPException(status_code=404, detail="Checkpoint not found")
            if approval["status"] != "PENDING":
                raise HTTPException(
                    status_code=409,
                    detail=f"Checkpoint is already {approval['status']} and cannot be approved",
                )

            if _checkpoint_expired(approval):
                deps.hitl_store.update_decision(
                    checkpoint_id,
                    manager.tenant_id,
                    status="EXPIRED",
                    decision_by=manager.manager_id,
                    decision_reason="Approval window exceeded 72h",
                )
                raise HTTPException(status_code=410, detail="Checkpoint approval expired")

            run_id = str(approval["run_id"])
            g_cfg = {"configurable": {"thread_id": f"{manager.tenant_id}:{run_id}"}}
            snapshot = await graph.aget_state(g_cfg)
            state_vals = snapshot.values or {}
            if (
                not snapshot.next
                or "payslip_id" not in state_vals
                or "engine_calc_id" not in state_vals
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Checkpoint is no longer paused awaiting approval",
                )

            token = mint_checkpoint_token(
                priv_key,
                run_id=run_id,
                tenant_id=manager.tenant_id,
                employee_id=str(approval["employee_id"]),
                payslip_id=str(state_vals["payslip_id"]),
                engine_calc_id=str(state_vals["engine_calc_id"]),
                adjustment_delta=str(approval["adjustment_delta"]),
                erp_record_version=body.expected_record_version,
                manager_id=manager.manager_id,
            )
            resumed = await graph.ainvoke(
                Command(
                    resume={
                        "action": "approve",
                        "checkpoint_token": token,
                        "expected_record_version": body.expected_record_version,
                        "manager_id": manager.manager_id,
                        "reason": body.reason,
                    }
                ),
                config=g_cfg,
            )
            if "__interrupt__" in resumed:
                intr = resumed["__interrupt__"][0].value
                return JSONResponse(
                    status_code=409,
                    content={
                        "status": "STALE_SUPERSEDED",
                        "superseded_checkpoint_id": checkpoint_id,
                        "checkpoint_id": intr["checkpoint_id"],
                        "erp_record_version": intr["erp_record_version"],
                        "adjustment_delta": intr["adjustment_delta"],
                        "diff_payload": intr["diff_payload"],
                        "citations": intr["citations"],
                        "message": (
                            "ERP record changed while paused. Diff recomputed; "
                            "fresh manager sign-off required."
                        ),
                    },
                )

            superseded_count = 0
            final_status = resumed.get("status", "COMMITTED")
            if final_status == "COMMITTED" and hasattr(
                deps.hitl_store, "supersede_sibling_pending"
            ):
                superseded_count = deps.hitl_store.supersede_sibling_pending(
                    tenant_id=manager.tenant_id,
                    employee_id=str(approval["employee_id"]),
                    erp_record_version=body.expected_record_version,
                    exclude_checkpoint_id=checkpoint_id,
                    decision_by=manager.manager_id,
                )

            return JSONResponse(
                status_code=200,
                content={
                    "status": final_status,
                    "run_id": run_id,
                    "checkpoint_id": checkpoint_id,
                    "superseded_siblings": superseded_count,
                    "reply": resumed.get("reply", ""),
                },
            )

    @app.post("/api/v1/hitl/approvals/{checkpoint_id}/reject")
    async def reject_hitl_checkpoint(
        checkpoint_id: str,
        body: RejectRequest,
        authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    ) -> JSONResponse:
        manager = _extract_manager(cfg, authorization)
        deps, _, graph = _get_runtime()

        owner = _find_approval_owner(deps.hitl_store, checkpoint_id)
        if owner is None:
            raise HTTPException(status_code=404, detail="Checkpoint not found")
        if owner != manager.tenant_id:
            raise HTTPException(status_code=403, detail="Cross-tenant rejection denied")

        lock = checkpoint_locks.setdefault(checkpoint_id, asyncio.Lock())
        async with lock:
            approval = deps.hitl_store.get_approval(checkpoint_id, manager.tenant_id)
            if approval is None:
                raise HTTPException(status_code=404, detail="Checkpoint not found")
            if approval["status"] != "PENDING":
                raise HTTPException(
                    status_code=409,
                    detail=f"Checkpoint is already {approval['status']} and cannot be rejected",
                )
            if _checkpoint_expired(approval):
                deps.hitl_store.update_decision(
                    checkpoint_id,
                    manager.tenant_id,
                    status="EXPIRED",
                    decision_by=manager.manager_id,
                    decision_reason="Approval window exceeded 72h",
                )
                raise HTTPException(status_code=410, detail="Checkpoint approval expired")

            run_id = str(approval["run_id"])
            g_cfg = {"configurable": {"thread_id": f"{manager.tenant_id}:{run_id}"}}
            snapshot = await graph.aget_state(g_cfg)
            if not snapshot.next:
                raise HTTPException(
                    status_code=409,
                    detail="Checkpoint is no longer paused awaiting approval",
                )
            resumed = await graph.ainvoke(
                Command(
                    resume={
                        "action": "reject",
                        "manager_id": manager.manager_id,
                        "reason": body.reason,
                    }
                ),
                config=g_cfg,
            )
            return JSONResponse(
                status_code=200,
                content={
                    "status": "REJECTED",
                    "run_id": run_id,
                    "checkpoint_id": checkpoint_id,
                    "reply": resumed.get("reply", ""),
                },
            )

    @app.get("/api/v1/traces")
    async def get_traces_list(
        tenant_id: Annotated[str | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 30,
    ) -> dict[str, Any]:
        items = list_traces(cfg.db_url, tenant_id=tenant_id, limit=limit)
        return {"tenant_id": tenant_id, "traces": items}

    @app.get("/api/v1/traces/{run_id}")
    async def get_trace(run_id: str) -> dict[str, Any]:
        detail = get_trace_detail(cfg.db_url, run_id, langfuse_host=cfg.langfuse_host)
        if detail is None:
            raise HTTPException(status_code=404, detail="Trace run not found")
        return detail

    @app.post("/api/v1/traces/{run_id}/replay", dependencies=[intake_guard])
    async def replay_trace(run_id: str) -> JSONResponse:
        original = get_dispute_snapshot(cfg.db_url, run_id)
        if original is None:
            raise HTTPException(status_code=404, detail="Trace run not found")

        deps, _, _ = _get_runtime()
        new_run_id = str(uuid.uuid4())
        deps.dispute_store.create_dispute(
            run_id=new_run_id,
            tenant_id=original["tenant_id"],
            channel="simulator",
            message_id=f"replay-{run_id[:8]}-{new_run_id[:8]}",
            redacted_text=original["redacted_text"],
            employee_id=original["employee_id"],
        )
        replayed = await _run_dispute(
            run_id=new_run_id,
            tenant_id=original["tenant_id"],
            redacted_text=original["redacted_text"],
            attachment_text="",
        )
        replayed_detail = get_dispute_snapshot(cfg.db_url, new_run_id) or {}
        orig_status = original["status"]
        new_status = replayed.get("status")
        orig_delta = original["adjustment_delta"]
        new_delta = replayed.get("adjustment_delta") or replayed_detail.get("adjustment_delta")
        orig_denial = original["denial_code"]
        new_denial = replayed.get("denial_code") or replayed_detail.get("denial_code")
        return JSONResponse(
            status_code=200,
            content={
                "original_run_id": run_id,
                "new_run_id": new_run_id,
                "tenant_id": original["tenant_id"],
                "original": {
                    "status": orig_status,
                    "adjustment_delta": orig_delta,
                    "denial_code": orig_denial,
                },
                "replayed": {
                    "status": new_status,
                    "adjustment_delta": new_delta,
                    "denial_code": new_denial,
                    "reply": replayed.get("reply", ""),
                    "citations": replayed.get("citations") or [],
                },
                "diff": {
                    "status_changed": orig_status != new_status,
                    "delta_changed": orig_delta != new_delta,
                    "denial_changed": orig_denial != new_denial,
                },
            },
        )

    @app.get("/api/v1/costs/ablations")
    async def get_costs_ablations() -> dict[str, Any]:
        return get_ablation_summary(cfg.db_url)

    @app.post("/api/v1/auth/demo-token")
    async def issue_demo_manager_token(body: DemoTokenRequest) -> dict[str, Any]:
        if not cfg.chaos_endpoints_enabled:
            raise HTTPException(
                status_code=403,
                detail="Demo token minting is disabled outside dev/demo environments",
            )
        allowed_tenants = {
            "tenant_logistics_za": "mgr_logistics_za",
            "tenant_retail_za": "mgr_retail_za",
        }
        if body.tenant_id not in allowed_tenants:
            raise HTTPException(status_code=400, detail=f"Unknown tenant_id: {body.tenant_id}")
        manager_id = body.manager_id.strip() or allowed_tenants[body.tenant_id]
        token = mint_manager_token(
            cfg.manager_auth_secret,
            manager_id=manager_id,
            tenant_id=body.tenant_id,
            role="payroll_manager",
        )
        return {
            "token": token,
            "tenant_id": body.tenant_id,
            "manager_id": manager_id,
            "role": "payroll_manager",
        }

    @app.post("/api/v1/simulator/mutate-erp")
    async def simulator_mutate_erp(body: MutateERPRequest) -> dict[str, Any]:
        if not cfg.chaos_endpoints_enabled:
            raise HTTPException(
                status_code=403,
                detail="Chaos/demo ERP mutation endpoint is disabled",
            )
        updated = mutate_erp_record_version(
            cfg.db_url,
            tenant_id=body.tenant_id,
            employee_id=body.employee_id,
            pay_period=body.pay_period,
        )
        if updated is None:
            raise HTTPException(status_code=404, detail="Payslip not found for tenant/employee")
        return updated

    @app.post("/api/v1/simulator/reset-demo")
    async def simulator_reset_demo() -> dict[str, Any]:
        if not cfg.chaos_endpoints_enabled:
            raise HTTPException(
                status_code=403,
                detail="Demo reset endpoint is disabled",
            )
        return reset_demo_payslips(cfg.db_url)

    return app


app = create_app()
__all__ = ["AppSettings", "app", "create_app"]
