from dataclasses import dataclass, field
from enum import StrEnum


class ChaosProfileName(StrEnum):
    NONE = "none"
    RATE_LIMIT_429_BURST = "rate_limit_429_burst"
    POST_COMMIT_500 = "post_commit_500"
    TAIL_LATENCY_10S = "tail_latency_10s"
    STALE_RECORD_BUMP = "stale_record_bump"
    MALFORMED_JSON = "malformed_json"
    INFINITE_PAGINATION = "infinite_pagination"


@dataclass
class ChaosConfig:
    profile: ChaosProfileName = ChaosProfileName.NONE
    burst_count: int = 2
    fail_count: int = 1
    latency_seconds: float = 10.0
    counters: dict[str, int] = field(default_factory=dict)

    def next_count(self, key: str) -> int:
        val = self.counters.get(key, 0) + 1
        self.counters[key] = val
        return val

    def reset(self) -> None:
        self.counters.clear()

    def to_dict(self) -> dict[str, object]:
        return {
            "profile": self.profile.value,
            "burst_count": self.burst_count,
            "fail_count": self.fail_count,
            "latency_seconds": self.latency_seconds,
        }
