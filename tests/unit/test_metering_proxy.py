import json
from decimal import Decimal

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from metering_proxy.app import create_app
from metering_proxy.breakers import BreakerTrippedError, CircuitBreakerStore
from metering_proxy.rates import compute_cost_usd


def test_rate_math_with_cache_read_and_write() -> None:
    # Haiku 5.5: $0.10/M fresh, $0.01/M read, $0.125/M write, $0.50/M output
    cost = compute_cost_usd(
        "claude-haiku-5.5",
        fresh_input_tokens=1000,
        cache_read_tokens=5000,
        cache_write_tokens=2000,
        output_tokens=500,
    )
    expected = (
        Decimal("0.00010000")
        + Decimal("0.00005000")
        + Decimal("0.00025000")
        + Decimal("0.00025000")
    )
    assert cost == expected


def test_breaker_trips_at_step_limit() -> None:
    store = CircuitBreakerStore(max_steps=6, max_ticket_usd=Decimal("0.05"))
    for _ in range(6):
        store.check_before_call("run-1")
        store.record("run-1", Decimal("0.001"), {"model": "claude-haiku-5.5"})
    with pytest.raises(BreakerTrippedError) as exc:
        store.check_before_call("run-1")
    assert exc.value.code == "BREAKER_STEP_LIMIT"


def test_breaker_trips_at_cost_limit() -> None:
    store = CircuitBreakerStore(max_steps=6, max_ticket_usd=Decimal("0.05"))
    store.check_before_call("run-2")
    store.record("run-2", Decimal("0.051"), {"model": "claude-opus-5.5"})
    with pytest.raises(BreakerTrippedError) as exc:
        store.check_before_call("run-2")
    assert exc.value.code == "BREAKER_COST_LIMIT"


async def test_proxy_records_usage_and_blocks_runaway_loop() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=json.dumps(
                {
                    "id": "msg_1",
                    "usage": {
                        "input_tokens": 1000,
                        "cache_read_input_tokens": 4000,
                        "cache_creation_input_tokens": 0,
                        "output_tokens": 500,
                    },
                }
            ),
            headers={"content-type": "application/json"},
        )

    store = CircuitBreakerStore(max_steps=2, max_ticket_usd=Decimal("0.05"))
    proxy_app = create_app(
        breaker_store=store,
        transport=httpx.MockTransport(handler),
    )

    async with AsyncClient(transport=ASGITransport(app=proxy_app), base_url="http://test") as ac:
        headers = {"X-Run-Id": "run-proxy-1", "X-Tenant-Id": "tenant_logistics_za"}
        r1 = await ac.post("/proxy/anthropic", json={"model": "claude-haiku-5.5"}, headers=headers)
        r2 = await ac.post("/proxy/anthropic", json={"model": "claude-haiku-5.5"}, headers=headers)
        r3 = await ac.post("/proxy/anthropic", json={"model": "claude-haiku-5.5"}, headers=headers)
        summary = await ac.get("/runs/run-proxy-1")

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 429
    assert r3.json()["error_code"] == "BREAKER_STEP_LIMIT"
    assert summary.json()["steps"] == 2
    assert Decimal(summary.json()["total_usd"]) == Decimal("0.00078000")
