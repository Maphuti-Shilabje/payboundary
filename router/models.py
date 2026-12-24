from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class AblationArm(StrEnum):
    ARM1A_OPUS = "arm1a_opus"
    ARM1B_SONNET = "arm1b_sonnet"
    ARM2_BOUNDARY_SINGLE = "arm2_boundary_single"
    ARM3_CACHED_TIERED = "arm3_cached_tiered"
    ARM4_GROQ_SCOUT = "arm4_groq_scout"


class RouterTier(StrEnum):
    BASELINE_OPUS = "baseline_opus"
    BASELINE_SONNET = "baseline_sonnet"
    TIER1_HAIKU = "tier1_haiku"
    TIER1_SCOUT = "tier1_scout"
    TIER2_SONNET = "tier2_sonnet"


@dataclass(frozen=True)
class RoutingRequest:
    arm: AblationArm = AblationArm.ARM3_CACHED_TIERED
    confidence: float = 0.92
    is_high_value: bool = False
    has_temporal_conflict: bool = False
    is_multimodal_degraded: bool = False
    requires_multi_hop: bool = False
    is_adversarial_suspect: bool = False


@dataclass(frozen=True)
class RoutingDecision:
    arm: AblationArm
    provider: str
    model: str
    router_tier: RouterTier
    use_cache: bool
    reason: str


@dataclass(frozen=True)
class PromptEnvelope:
    static_prefix_blocks: tuple[dict[str, Any], ...]
    dynamic_ticket_block: str
    cache_prefix_hash: str
    tool_names: tuple[str, ...] = field(default_factory=tuple)
