from router.models import AblationArm, RouterTier, RoutingDecision, RoutingRequest

DEFAULT_CONFIDENCE_THRESHOLD = 0.75


class TieredModelRouter:
    """Pure, framework-free DI router for Arms 1a, 1b, 2, 3, and 4."""

    def __init__(self, *, confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD) -> None:
        self._confidence_threshold = confidence_threshold

    def _escalation_reasons(self, req: RoutingRequest) -> list[str]:
        reasons: list[str] = []
        if req.confidence < self._confidence_threshold:
            reasons.append("low_confidence")
        if req.has_temporal_conflict:
            reasons.append("temporal_conflict")
        if req.is_multimodal_degraded:
            reasons.append("multimodal_degraded")
        if req.is_high_value:
            reasons.append("high_value_hitl")
        if req.requires_multi_hop:
            reasons.append("multi_hop_policy")
        if req.is_adversarial_suspect:
            reasons.append("adversarial_suspect")
        return reasons

    def route(self, req: RoutingRequest) -> RoutingDecision:
        if req.arm == AblationArm.ARM1A_OPUS:
            return RoutingDecision(
                arm=req.arm,
                provider="anthropic",
                model="claude-opus-5.5",
                router_tier=RouterTier.BASELINE_OPUS,
                use_cache=False,
                reason="naive_uncached_opus_baseline",
            )
        if req.arm == AblationArm.ARM1B_SONNET:
            return RoutingDecision(
                arm=req.arm,
                provider="anthropic",
                model="claude-sonnet-5.5",
                router_tier=RouterTier.BASELINE_SONNET,
                use_cache=False,
                reason="naive_uncached_sonnet_baseline",
            )
        if req.arm == AblationArm.ARM2_BOUNDARY_SINGLE:
            return RoutingDecision(
                arm=req.arm,
                provider="anthropic",
                model="claude-sonnet-5.5",
                router_tier=RouterTier.TIER2_SONNET,
                use_cache=False,
                reason="boundary_single_uncached_sonnet",
            )

        reasons = self._escalation_reasons(req)
        if reasons:
            return RoutingDecision(
                arm=req.arm,
                provider="anthropic",
                model="claude-sonnet-5.5",
                router_tier=RouterTier.TIER2_SONNET,
                use_cache=True,
                reason=f"escalated:{','.join(reasons)}",
            )

        if req.arm == AblationArm.ARM4_GROQ_SCOUT:
            return RoutingDecision(
                arm=req.arm,
                provider="groq",
                model="llama-4-scout",
                router_tier=RouterTier.TIER1_SCOUT,
                use_cache=False,
                reason="routine_groq_scout",
            )

        return RoutingDecision(
            arm=req.arm,
            provider="anthropic",
            model="claude-haiku-5.5",
            router_tier=RouterTier.TIER1_HAIKU,
            use_cache=True,
            reason="routine_cached_haiku",
        )
