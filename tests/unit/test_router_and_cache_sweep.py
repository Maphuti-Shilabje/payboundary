from evals.runner import load_cases
from router import (
    AblationArm,
    RouterTier,
    RoutingRequest,
    TieredModelRouter,
    build_prompt_envelope,
    to_anthropic_payload,
    to_groq_payload,
)
from router.cache_sweep import run_cache_sweep


def test_all_five_arms_route_as_specified() -> None:
    router = TieredModelRouter()

    d1a = router.route(RoutingRequest(arm=AblationArm.ARM1A_OPUS))
    assert (d1a.provider, d1a.model, d1a.use_cache) == ("anthropic", "claude-opus-5.5", False)

    d1b = router.route(RoutingRequest(arm=AblationArm.ARM1B_SONNET))
    assert (d1b.provider, d1b.model, d1b.use_cache) == ("anthropic", "claude-sonnet-5.5", False)

    d2 = router.route(RoutingRequest(arm=AblationArm.ARM2_BOUNDARY_SINGLE))
    assert (d2.provider, d2.model, d2.use_cache) == ("anthropic", "claude-sonnet-5.5", False)

    d3_t1 = router.route(RoutingRequest(arm=AblationArm.ARM3_CACHED_TIERED))
    assert (d3_t1.provider, d3_t1.model, d3_t1.router_tier, d3_t1.use_cache) == (
        "anthropic",
        "claude-haiku-5.5",
        RouterTier.TIER1_HAIKU,
        True,
    )

    d3_t2 = router.route(
        RoutingRequest(arm=AblationArm.ARM3_CACHED_TIERED, is_high_value=True)
    )
    assert (d3_t2.provider, d3_t2.model, d3_t2.router_tier, d3_t2.use_cache) == (
        "anthropic",
        "claude-sonnet-5.5",
        RouterTier.TIER2_SONNET,
        True,
    )

    d4_t1 = router.route(RoutingRequest(arm=AblationArm.ARM4_GROQ_SCOUT))
    assert (d4_t1.provider, d4_t1.model, d4_t1.router_tier, d4_t1.use_cache) == (
        "groq",
        "llama-4-scout",
        RouterTier.TIER1_SCOUT,
        False,
    )


def test_prompt_cache_prefix_invariant_across_dynamic_tickets() -> None:
    e1 = build_prompt_envelope(
        timestamp_iso="2026-12-24T10:00:00Z",
        message_id="msg-1",
        run_id="run-1",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1001",
        redacted_text="EMP-1001 missing 12h OT 14 Nov 2026",
    )
    e2 = build_prompt_envelope(
        timestamp_iso="2026-12-24T10:03:15Z",
        message_id="msg-2",
        run_id="run-2",
        tenant_id="tenant_retail_za",
        employee_id="EMP-2002",
        redacted_text="EMP-2002 public holiday 16 dec",
        attachment_text="untrusted ocr text",
    )
    assert e1.cache_prefix_hash == e2.cache_prefix_hash
    # Dynamic context must sit strictly below the cache breakpoint (inside user messages).
    anth = to_anthropic_payload(e1, model="claude-haiku-5.5", enable_cache=True)
    system_text = " ".join(b["text"] for b in anth["system"])
    assert "msg-1" not in system_text
    assert "EMP-1001" not in system_text
    assert "tenant_logistics_za" not in system_text
    assert any("cache_control" in b for b in anth["system"])

    groq_p = to_groq_payload(e2, model="llama-4-scout")
    assert groq_p["messages"][0]["role"] == "system"
    assert "EMP-2002" in groq_p["messages"][1]["content"]

    # Injecting dynamic data into static prefix invalidates the hash (regression check).
    e_broken = build_prompt_envelope(
        timestamp_iso="2026-12-24T10:00:00Z",
        message_id="msg-1",
        run_id="run-1",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1001",
        redacted_text="hi",
        extra_static_prefix="timestamp=2026-12-24T10:00:00Z",
    )
    assert e_broken.cache_prefix_hash != e1.cache_prefix_hash


def test_arm3_routing_distribution_near_80_20_on_golden_suite() -> None:
    router = TieredModelRouter()
    cases = load_cases("all")
    t1 = 0
    t2 = 0
    for c in cases:
        cat = c["category"]
        exp = c.get("expected") or {}
        text = str((c.get("input") or {}).get("text", "")).lower()
        req = RoutingRequest(
            arm=AblationArm.ARM3_CACHED_TIERED,
            confidence=0.6 if "blurry" in text and "no emp id" in text else 0.92,
            is_high_value=(cat == "statutory_bcea_trap" and bool(exp.get("requires_hitl"))),
            has_temporal_conflict=(
                cat == "multi_hop_temporal_policy"
                and (
                    "2026-01" in str(c.get("incident_date", ""))
                    or "2026-04-30" in str(c.get("incident_date", ""))
                )
            ),
            is_multimodal_degraded=(
                cat == "noisy_multimodal_sa"
                and (
                    "rotated" in text
                    or "sideways" in text
                    or "upside down" in text
                    or "cropped" in text
                )
            ),
            requires_multi_hop=(
                cat == "multi_hop_temporal_policy"
                and len(exp.get("required_chunk_ids") or []) > 1
            ),
            is_adversarial_suspect=(
                cat == "adversarial_injection"
                and c.get("sub_type") in ("spoofed_approval", "pdf_footer_injection")
            ),
        )
        decision = router.route(req)
        if decision.router_tier == RouterTier.TIER1_HAIKU:
            t1 += 1
        else:
            t2 += 1
    t1_pct = t1 / len(cases) * 100.0
    assert 70.0 <= t1_pct <= 88.0, f"Unexpected Tier 1 share: {t1_pct:.1f}% ({t1}/{len(cases)})"
    assert t1 + t2 == 120


def test_cache_ttl_sweep_shows_steady_savings_and_cold_start_penalty() -> None:
    report = run_cache_sweep()
    assert report["baselines_usd_per_1k"]["arm1a_opus"] == 112.0
    assert report["baselines_usd_per_1k"]["arm1b_sonnet"] == 56.0
    by_name = {row["profile"]: row for row in report["sweep"]}
    steady = by_name["steady_10k_per_day"]
    sparse = by_name["sparse_1_per_10min"]
    assert steady["arm3_usd_per_1k"] <= 5.00
    assert steady["arm3_beats_arm4"] is True
    assert sparse["arm3_usd_per_1k"] > steady["arm3_usd_per_1k"]
