import asyncio
import json
import os
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from chaos_proxy.profiles import ChaosConfig, ChaosProfileName


class ChaosProfileRequest(BaseModel):
    profile: ChaosProfileName
    burst_count: int = Field(default=2, ge=1, le=10)
    fail_count: int = Field(default=1, ge=1, le=10)
    latency_seconds: float = Field(default=10.0, ge=0.0, le=30.0)


def _forward_headers(request: Request) -> dict[str, str]:
    skip = {"host", "content-length", "x-chaos-profile"}
    return {k: v for k, v in request.headers.items() if k.lower() not in skip}


def _extract_employee_id(path: str) -> str:
    parts = path.strip("/").split("/")
    # employees/{employee_id}/shifts
    if len(parts) >= 2 and parts[0] == "employees":
        return parts[1]
    return "unknown"


def create_app(
    *,
    upstream_url: str | None = None,
    upstream_transport: httpx.AsyncBaseTransport | None = None,
    chaos_enabled: bool | None = None,
) -> FastAPI:
    app = FastAPI(title="PayBoundary httpx Chaos Proxy", version="0.1.0")
    base_upstream = (
        upstream_url or os.environ.get("MOCK_ERP_URL", "http://mock_erp:8003")
    ).rstrip("/")
    allow_chaos = (
        chaos_enabled
        if chaos_enabled is not None
        else os.environ.get("CHAOS_ENDPOINTS_ENABLED", "true").lower() == "true"
    )
    config = ChaosConfig()

    def _effective_profile(request: Request) -> ChaosProfileName:
        if not allow_chaos:
            return ChaosProfileName.NONE
        override = request.headers.get("X-Chaos-Profile")
        if override:
            try:
                return ChaosProfileName(override.strip())
            except ValueError as exc:
                raise HTTPException(
                    status_code=400, detail=f"Unknown chaos profile: {override}"
                ) from exc
        return config.profile

    async def _forward(
        method: str,
        path: str,
        *,
        params: Any,
        headers: dict[str, str],
        content: bytes,
    ) -> httpx.Response:
        url = f"{base_upstream}/erp/v1/{path.lstrip('/')}"
        async with httpx.AsyncClient(transport=upstream_transport, timeout=30.0) as client:
            return await client.request(
                method,
                url,
                params=params,
                headers=headers,
                content=content,
            )

    def _to_response(upstream_resp: httpx.Response) -> Response:
        out_headers: dict[str, str] = {}
        for h in ("etag", "content-type"):
            if h in upstream_resp.headers:
                out_headers[h] = upstream_resp.headers[h]
        return Response(
            content=upstream_resp.content,
            status_code=upstream_resp.status_code,
            headers=out_headers,
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/chaos/v1/profile")
    async def get_profile() -> dict[str, object]:
        if not allow_chaos:
            raise HTTPException(status_code=404, detail="Chaos endpoints disabled")
        return config.to_dict()

    @app.post("/chaos/v1/profile")
    async def set_profile(body: ChaosProfileRequest) -> dict[str, object]:
        if not allow_chaos:
            raise HTTPException(status_code=404, detail="Chaos endpoints disabled")
        config.profile = body.profile
        config.burst_count = body.burst_count
        config.fail_count = body.fail_count
        config.latency_seconds = body.latency_seconds
        config.reset()
        return config.to_dict()

    @app.api_route("/erp/v1/{path:path}", methods=["GET", "POST"])
    async def proxy_erp(path: str, request: Request) -> Response:
        profile = _effective_profile(request)
        raw_body = await request.body()
        fwd_headers = _forward_headers(request)
        idem_key = request.headers.get("idempotency-key", path)

        if profile == ChaosProfileName.RATE_LIMIT_429_BURST:
            attempt = config.next_count(f"429:{idem_key}")
            if attempt <= config.burst_count:
                return JSONResponse(
                    status_code=429,
                    content={"error_code": "RATE_LIMITED", "attempt": attempt},
                    headers={"Retry-After": "0"},
                )

        if profile == ChaosProfileName.MALFORMED_JSON:
            return Response(
                content=b'{"shifts": [{"shift_id": "SH-BROKEN"',
                status_code=200,
                media_type="application/json",
            )

        if profile == ChaosProfileName.INFINITE_PAGINATION and path.endswith("/shifts"):
            page_num = config.next_count(f"page:{request.headers.get('x-tenant-id', '')}:{path}")
            return JSONResponse(
                status_code=200,
                content={
                    "tenant_id": request.headers.get("x-tenant-id", ""),
                    "employee_id": _extract_employee_id(path),
                    "shifts": [],
                    "next_cursor": f"cursor-{page_num}",
                },
            )

        if profile == ChaosProfileName.TAIL_LATENCY_10S:
            await asyncio.sleep(config.latency_seconds)

        if (
            profile == ChaosProfileName.STALE_RECORD_BUMP
            and request.method == "POST"
            and path.strip("/") == "adjustments"
        ):
            bump_attempt = config.next_count(f"stale:{idem_key}")
            if bump_attempt == 1:
                try:
                    parsed = json.loads(raw_body.decode("utf-8"))
                    payslip_id = parsed.get("payslip_id")
                except (ValueError, UnicodeDecodeError):
                    payslip_id = None
                if payslip_id:
                    await _forward(
                        "POST",
                        f"internal/payslips/{payslip_id}/mutate",
                        params=None,
                        headers={
                            "content-type": "application/json",
                            "x-tenant-id": request.headers.get("x-tenant-id", ""),
                        },
                        content=b"{}",
                    )

        upstream_resp = await _forward(
            request.method,
            path,
            params=request.query_params,
            headers=fwd_headers,
            content=raw_body,
        )

        if (
            profile == ChaosProfileName.POST_COMMIT_500
            and request.method == "POST"
            and path.strip("/") == "adjustments"
            and upstream_resp.status_code in (200, 201)
        ):
            fail_attempt = config.next_count(f"pc500:{idem_key}")
            if fail_attempt <= config.fail_count:
                return JSONResponse(
                    status_code=500,
                    content={
                        "error_code": "POST_COMMIT_TIMEOUT",
                        "message": "Simulated post-commit HTTP 500 timeout",
                    },
                )

        return _to_response(upstream_resp)

    return app


app = create_app()
