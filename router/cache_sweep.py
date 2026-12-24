import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from metering_proxy.rates import compute_cost_usd

CACHE_TTL_SECONDS = 300.0
SECONDS_PER_DAY = 86400.0
STATIC_PREFIX_TOKENS = 3200


@dataclass(frozen=True)
class TrafficProfile:
    name: str
    tickets_per_day: float

    @property
    def mean_gap_seconds(self) -> float:
        return SECONDS_PER_DAY / self.tickets_per_day


TRAFFIC_PROFILES: tuple[TrafficProfile, ...] = (
    TrafficProfile("steady_10k_per_day", 10000.0),
    TrafficProfile("moderate_1k_per_day", 1000.0),
    TrafficProfile("burst_1_per_min", 1440.0),
    TrafficProfile("warm_1_per_4min", 360.0),
    TrafficProfile("cold_1_per_6min", 240.0),
    TrafficProfile("sparse_1_per_10min", 144.0),
)


def _write_probability(tickets_per_day: float, tier_share: float) -> float:
    tier_tpd = max(tickets_per_day * tier_share, 1e-6)
    ttl_windows_per_day = SECONDS_PER_DAY / CACHE_TTL_SECONDS
    return min(1.0, ttl_windows_per_day / tier_tpd)


def _arm3_cost_per_1k(tickets_per_day: float, tier1_share: float = 0.80) -> dict[str, Any]:
    tier2_share = 1.0 - tier1_share
    w1 = _write_probability(tickets_per_day, tier1_share)
    w2 = _write_probability(tickets_per_day, tier2_share)

    t1_write_tok = int(round(STATIC_PREFIX_TOKENS * w1))
    t1_read_tok = 6400 - min(3200, t1_write_tok)
    t1_cost = compute_cost_usd(
        "claude-haiku-5.5",
        fresh_input_tokens=1800,
        cache_read_tokens=t1_read_tok,
        cache_write_tokens=t1_write_tok,
        output_tokens=700,
    )

    t2_write_tok = int(round(STATIC_PREFIX_TOKENS * w2))
    t2_read_tok = 8000 - min(3200, t2_write_tok)
    t2_cost = compute_cost_usd(
        "claude-sonnet-5.5",
        fresh_input_tokens=2500,
        cache_read_tokens=t2_read_tok,
        cache_write_tokens=t2_write_tok,
        output_tokens=1200,
    )

    blended_1k = (
        Decimal(str(tier1_share)) * t1_cost + Decimal(str(tier2_share)) * t2_cost
    ) * Decimal("1000")
    blended_writes_per_1k = (tier1_share * w1 + tier2_share * w2) * 1000.0
    cache_hit_pct = (1.0 - (tier1_share * w1 + tier2_share * w2)) * 100.0
    return {
        "usd_per_1k": round(float(blended_1k), 2),
        "cache_writes_per_1k": round(blended_writes_per_1k, 1),
        "cache_hit_pct": round(cache_hit_pct, 1),
    }


def _arm4_cost_per_1k(tickets_per_day: float, tier1_share: float = 0.80) -> dict[str, Any]:
    tier2_share = 1.0 - tier1_share
    w2 = _write_probability(tickets_per_day, tier2_share)

    t1_cost = compute_cost_usd(
        "llama-4-scout",
        fresh_input_tokens=8200,
        output_tokens=700,
    )
    t2_write_tok = int(round(STATIC_PREFIX_TOKENS * w2))
    t2_read_tok = 8000 - min(3200, t2_write_tok)
    t2_cost = compute_cost_usd(
        "claude-sonnet-5.5",
        fresh_input_tokens=2500,
        cache_read_tokens=t2_read_tok,
        cache_write_tokens=t2_write_tok,
        output_tokens=1200,
    )
    blended_1k = (
        Decimal(str(tier1_share)) * t1_cost + Decimal(str(tier2_share)) * t2_cost
    ) * Decimal("1000")
    return {"usd_per_1k": round(float(blended_1k), 2)}


def run_cache_sweep() -> dict[str, Any]:
    arm1a = float(
        compute_cost_usd("claude-opus-5.5", fresh_input_tokens=14400, output_tokens=2720)
        * Decimal("1000")
    )
    arm1b = float(
        compute_cost_usd("claude-sonnet-5.5", fresh_input_tokens=14400, output_tokens=2720)
        * Decimal("1000")
    )
    arm2 = float(
        (
            Decimal("0.80")
            * compute_cost_usd("claude-sonnet-5.5", fresh_input_tokens=8200, output_tokens=700)
            + Decimal("0.20")
            * compute_cost_usd("claude-sonnet-5.5", fresh_input_tokens=10500, output_tokens=1200)
        )
        * Decimal("1000")
    )

    rows: list[dict[str, Any]] = []
    for prof in TRAFFIC_PROFILES:
        a3 = _arm3_cost_per_1k(prof.tickets_per_day)
        a4 = _arm4_cost_per_1k(prof.tickets_per_day)
        rows.append(
            {
                "profile": prof.name,
                "tickets_per_day": prof.tickets_per_day,
                "mean_gap_seconds": round(prof.mean_gap_seconds, 1),
                "arm3_usd_per_1k": a3["usd_per_1k"],
                "arm3_cache_writes_per_1k": a3["cache_writes_per_1k"],
                "arm3_cache_hit_pct": a3["cache_hit_pct"],
                "arm4_usd_per_1k": a4["usd_per_1k"],
                "arm3_beats_arm4": a3["usd_per_1k"] < a4["usd_per_1k"],
            }
        )

    return {
        "basis": "modeled_rate_card",
        "cache_ttl_seconds": int(CACHE_TTL_SECONDS),
        "static_prefix_tokens": STATIC_PREFIX_TOKENS,
        "baselines_usd_per_1k": {
            "arm1a_opus": round(arm1a, 2),
            "arm1b_sonnet": round(arm1b, 2),
            "arm2_boundary_single": round(arm2, 2),
        },
        "sweep": rows,
    }


def main() -> None:
    report = run_cache_sweep()
    out = Path("evals/results/cache_sweep.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
