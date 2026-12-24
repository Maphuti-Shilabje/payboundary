from datetime import date

import httpx
import pytest

from chaos_proxy.app import create_app
from chaos_proxy.profiles import ChaosProfileName
from mcp_server.http_erp import ERPBreakerTrippedError, ERPExhaustedError, ResilientHTTPErpClient


class _SyncASGIBridge(httpx.BaseTransport):
    def __init__(self, app) -> None:
        import asyncio
        import threading

        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://chaos_proxy:8002",
        )
        self._closed = False

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        import asyncio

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
        import asyncio

        if self._closed:
            return
        self._closed = True
        asyncio.run_coroutine_threadsafe(self._client.aclose(), self._loop).result(timeout=5.0)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5.0)


async def test_chaos_profile_control_and_disabled_flag() -> None:
    app = create_app(chaos_enabled=True)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://chaos") as client:
        assert (await client.get("/health")).status_code == 200
        g = await client.get("/chaos/v1/profile")
        assert g.status_code == 200
        assert g.json()["profile"] == "none"

        p = await client.post(
            "/chaos/v1/profile",
            json={"profile": "tail_latency_10s"},
        )
        assert p.status_code == 200
        assert p.json()["profile"] == "tail_latency_10s"
        assert p.json()["latency_seconds"] == 10.0

    disabled = create_app(chaos_enabled=False)
    t_dis = httpx.ASGITransport(app=disabled)
    async with httpx.AsyncClient(transport=t_dis, base_url="http://chaos") as client:
        assert (await client.get("/chaos/v1/profile")).status_code == 404
        assert (
            await client.post("/chaos/v1/profile", json={"profile": "malformed_json"})
        ).status_code == 404


def test_chaos_malformed_json_and_infinite_pagination_breaker() -> None:
    chaos_app = create_app(chaos_enabled=True)
    bridge = _SyncASGIBridge(chaos_app)
    try:
        bad_client = ResilientHTTPErpClient(
            transport=bridge,
            max_retries=2,
            base_backoff_s=0.0,
            chaos_profile=ChaosProfileName.MALFORMED_JSON.value,
        )
        with pytest.raises(ERPExhaustedError, match="malformed JSON"):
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
        with pytest.raises(ERPBreakerTrippedError, match="6 pages"):
            loop_client.get_shifts(
                "tenant_logistics_za", "EMP-1001", date(2026, 11, 1), date(2026, 11, 30)
            )
    finally:
        bridge.shutdown()


async def test_chaos_429_burst_and_tail_latency_header() -> None:
    async def ok_upstream(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    chaos_app = create_app(
        upstream_transport=httpx.MockTransport(ok_upstream),
        chaos_enabled=True,
    )
    transport = httpx.ASGITransport(app=chaos_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://chaos") as client:
        await client.post(
            "/chaos/v1/profile",
            json={"profile": "rate_limit_429_burst", "burst_count": 2},
        )
        assert (
            await client.get("/erp/v1/employees/EMP-1001/payslips/2026-11")
        ).status_code == 429
        assert (
            await client.get("/erp/v1/employees/EMP-1001/payslips/2026-11")
        ).status_code == 429
        r3 = await client.get("/erp/v1/employees/EMP-1001/payslips/2026-11")
        assert r3.status_code == 200
        assert r3.json() == {"ok": True}

        # Fast-forward latency duration to test delay wiring without slowing CI.
        await client.post(
            "/chaos/v1/profile",
            json={"profile": "tail_latency_10s", "latency_seconds": 0.05},
        )
        r_lat = await client.get("/erp/v1/employees/EMP-1001/payslips/2026-11")
        assert r_lat.status_code == 200
