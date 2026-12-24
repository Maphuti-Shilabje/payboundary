import os
import time
from decimal import Decimal
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from metering_proxy.breakers import BreakerTrippedError, CircuitBreakerStore
from metering_proxy.pg_store import record_metering_event
from metering_proxy.rates import compute_cost_usd

ANTHROPIC_UPSTREAM = "https://api.anthropic.com/v1/messages"
GROQ_UPSTREAM = "https://api.groq.com/openai/v1/chat/completions"


def extract_usage(provider: str, payload: dict[str, Any]) -> tuple[int, int, int, int]:
    usage = payload.get("usage") or {}
    if provider == "anthropic":
        return (
            int(usage.get("input_tokens", 0)),
            int(usage.get("cache_read_input_tokens", 0)),
            int(usage.get("cache_creation_input_tokens", 0)),
            int(usage.get("output_tokens", 0)),
        )
    return (
        int(usage.get("prompt_tokens", 0)),
        0,
        0,
        int(usage.get("completion_tokens", 0)),
    )


def create_app(
    *,
    breaker_store: CircuitBreakerStore | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    app = FastAPI(title="PayBoundary Metering Proxy", version="0.1.0")
    store = breaker_store or CircuitBreakerStore()

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/runs/{run_id}")
    async def run_summary(run_id: str) -> dict[str, Any]:
        return store.get_summary(run_id)

    @app.post("/proxy/{provider}")
    async def proxy_completion(
        provider: str,
        request: Request,
        x_run_id: str = Header(..., alias="X-Run-Id"),
        x_tenant_id: str = Header(..., alias="X-Tenant-Id"),
        x_ablation_arm: str = Header("arm3_cached_tiered", alias="X-Ablation-Arm"),
        x_router_tier: str = Header("tier1_haiku", alias="X-Router-Tier"),
    ) -> JSONResponse:
        if provider not in ("anthropic", "groq"):
            raise HTTPException(status_code=400, detail=f"Unsupported provider: {provider}")

        try:
            store.check_before_call(x_run_id)
        except BreakerTrippedError as exc:
            return JSONResponse(
                status_code=429,
                content={
                    "ok": False,
                    "error_code": exc.code,
                    "message": str(exc),
                    "breaker_tripped": True,
                },
            )

        body = await request.json()
        model = body.get("model", "")
        upstream = ANTHROPIC_UPSTREAM if provider == "anthropic" else GROQ_UPSTREAM
        headers = {"content-type": "application/json"}
        if provider == "anthropic":
            headers["x-api-key"] = os.environ.get("ANTHROPIC_API_KEY", "")
            headers["anthropic-version"] = "2023-06-01"
        else:
            headers["authorization"] = f"Bearer {os.environ.get('GROQ_API_KEY', '')}"

        t0 = time.perf_counter()
        async with httpx.AsyncClient(transport=transport, timeout=30.0) as client:
            resp = await client.post(upstream, json=body, headers=headers)
        latency_ms = int((time.perf_counter() - t0) * 1000)

        data = resp.json()
        fresh_in, cache_read, cache_write, out_tok = extract_usage(provider, data)
        try:
            billed_usd = compute_cost_usd(
                model,
                fresh_input_tokens=fresh_in,
                cache_read_tokens=cache_read,
                cache_write_tokens=cache_write,
                output_tokens=out_tok,
            )
        except KeyError:
            billed_usd = Decimal("0.00000000")

        usage_state = store.record(
            x_run_id,
            billed_usd,
            {
                "run_id": x_run_id,
                "tenant_id": x_tenant_id,
                "ablation_arm": x_ablation_arm,
                "provider": provider,
                "model": model,
                "router_tier": x_router_tier,
                "fresh_input_tokens": fresh_in,
                "cache_read_tokens": cache_read,
                "cache_write_tokens": cache_write,
                "output_tokens": out_tok,
                "latency_ms": latency_ms,
                "breaker_tripped": False,
            },
        )
        db_url = os.environ.get("DATABASE_URL", "")
        if db_url and usage_state.events:
            record_metering_event(db_url, usage_state.events[-1])
        return JSONResponse(status_code=resp.status_code, content=data)

    return app


app = create_app()
