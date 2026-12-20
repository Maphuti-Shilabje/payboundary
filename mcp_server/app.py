import os
from datetime import date
from typing import Any

import psycopg
from fastapi import FastAPI, Header
from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel

from backend.retrieval.retriever import HybridPolicyRetriever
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


class _LazyRetriever:
    def __init__(self, db_url: str | None = None) -> None:
        self._db_url = db_url or os.environ.get("DATABASE_URL")

    def search(
        self,
        query: str,
        *,
        tenant_id: str,
        incident_date: date,
        top_k: int = 5,
    ) -> list[Any]:
        if not self._db_url:
            raise RuntimeError("DATABASE_URL is not configured")
        with psycopg.connect(self._db_url) as conn:
            return HybridPolicyRetriever(conn).search(
                query,
                tenant_id=tenant_id,
                incident_date=incident_date,
                top_k=top_k,
            )


class ToolCallRequest(BaseModel):
    tool_name: str
    arguments: dict[str, Any]


def build_default_proxy() -> CapabilityPolicyProxy:
    pub_b64 = os.environ.get("HITL_ED25519_PUBLIC_KEY")
    if not pub_b64:
        # Dev-only ephemeral public key so importing app never crashes; rejects forged tokens.
        _, pub_b64 = generate_ed25519_keypair()
    secret = os.environ.get("MCP_CALLER_TOKEN_SECRET", "dev-insecure-mcp-caller-secret")
    db_url = os.environ.get("DATABASE_URL")
    return CapabilityPolicyProxy(
        audit_store=PostgresAuditStore(db_url=db_url),
        nonce_store=PostgresNonceStore(db_url=db_url),
        calc_store=PostgresEngineCalcStore(db_url=db_url),
        erp_client=DirectERPToolClient(PostgresERPStore(db_url=db_url)),
        retriever=_LazyRetriever(db_url=db_url),
        hr_store=PostgresHREscalationStore(db_url=db_url),
        hitl_public_key=load_public_key(pub_b64),
        caller_token_secret=secret,
    )


def build_mcp_server(proxy: CapabilityPolicyProxy) -> MCPServer:
    mcp_srv = MCPServer(
        name="payboundary-mcp",
        version="2.0.0",
        instructions="Stateless capability-scoped payroll ERP boundary.",
    )

    @mcp_srv.tool()
    def get_employee_payslip(
        employee_id: str,
        pay_period: str,
        caller_token: str,
    ) -> dict[str, Any]:
        return proxy.execute_tool(
            "get_employee_payslip",
            {"employee_id": employee_id, "pay_period": pay_period},
            caller_token,
        )

    @mcp_srv.tool()
    def get_shift_roster(
        employee_id: str,
        date_from: str,
        date_to: str,
        caller_token: str,
    ) -> dict[str, Any]:
        return proxy.execute_tool(
            "get_shift_roster",
            {"employee_id": employee_id, "date_from": date_from, "date_to": date_to},
            caller_token,
        )

    @mcp_srv.tool()
    def lookup_policy_citations(
        query: str,
        incident_date: str,
        caller_token: str,
        top_k: int = 5,
    ) -> dict[str, Any]:
        return proxy.execute_tool(
            "lookup_policy_citations",
            {"query": query, "incident_date": incident_date, "top_k": top_k},
            caller_token,
        )

    @mcp_srv.tool()
    def propose_payroll_adjustment(
        employee_id: str,
        payslip_id: str,
        engine_calc_id: str,
        adjustment_delta: str,
        caller_token: str,
    ) -> dict[str, Any]:
        return proxy.execute_tool(
            "propose_payroll_adjustment",
            {
                "employee_id": employee_id,
                "payslip_id": payslip_id,
                "engine_calc_id": engine_calc_id,
                "adjustment_delta": adjustment_delta,
            },
            caller_token,
        )

    @mcp_srv.tool()
    def create_payroll_adjustment(
        employee_id: str,
        payslip_id: str,
        engine_calc_id: str,
        adjustment_delta: str,
        expected_record_version: int,
        idempotency_key: str,
        caller_token: str,
        checkpoint_token: str | None = None,
    ) -> dict[str, Any]:
        args: dict[str, Any] = {
            "employee_id": employee_id,
            "payslip_id": payslip_id,
            "engine_calc_id": engine_calc_id,
            "adjustment_delta": adjustment_delta,
            "expected_record_version": expected_record_version,
            "idempotency_key": idempotency_key,
            "checkpoint_token": checkpoint_token,
        }
        return proxy.execute_tool("create_payroll_adjustment", args, caller_token)

    @mcp_srv.tool()
    def escalate_to_hr(
        category: str,
        redacted_summary: str,
        caller_token: str,
    ) -> dict[str, Any]:
        return proxy.execute_tool(
            "escalate_to_hr",
            {"category": category, "redacted_summary": redacted_summary},
            caller_token,
        )

    return mcp_srv


def create_app(*, proxy: CapabilityPolicyProxy | None = None) -> FastAPI:
    active_proxy = proxy or build_default_proxy()
    mcp_srv = build_mcp_server(active_proxy)
    mcp_http_app = mcp_srv.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
    )

    app = FastAPI(title="PayBoundary Stateless MCP Policy Proxy", version="2.0.0")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/tools/call")
    async def call_tool(
        body: ToolCallRequest,
        x_caller_token: str = Header("", alias="X-Caller-Token"),
    ) -> dict[str, Any]:
        return active_proxy.execute_tool(body.tool_name, body.arguments, x_caller_token)

    app.mount("/mcp", mcp_http_app)
    return app


app = create_app()
