from dataclasses import dataclass, field
from decimal import Decimal

MAX_STEPS = 6
MAX_TICKET_USD = Decimal("0.05")


class BreakerTrippedError(RuntimeError):
    def __init__(self, code: str, message: str, run_id: str) -> None:
        super().__init__(message)
        self.code = code
        self.run_id = run_id


@dataclass
class RunUsage:
    steps: int = 0
    total_usd: Decimal = Decimal("0.00")
    events: list[dict] = field(default_factory=list)


class CircuitBreakerStore:
    def __init__(
        self,
        max_steps: int = MAX_STEPS,
        max_ticket_usd: Decimal = MAX_TICKET_USD,
    ) -> None:
        self.max_steps = max_steps
        self.max_ticket_usd = max_ticket_usd
        self._runs: dict[str, RunUsage] = {}

    def _get(self, run_id: str) -> RunUsage:
        return self._runs.setdefault(run_id, RunUsage())

    def check_before_call(self, run_id: str) -> RunUsage:
        usage = self._get(run_id)
        if usage.steps >= self.max_steps:
            raise BreakerTrippedError(
                code="BREAKER_STEP_LIMIT",
                message=f"Run {run_id} hit step limit ({self.max_steps})",
                run_id=run_id,
            )
        if usage.total_usd >= self.max_ticket_usd:
            raise BreakerTrippedError(
                code="BREAKER_COST_LIMIT",
                message=f"Run {run_id} hit cost limit (${self.max_ticket_usd})",
                run_id=run_id,
            )
        return usage

    def record(self, run_id: str, billed_usd: Decimal, event: dict) -> RunUsage:
        usage = self._get(run_id)
        usage.steps += 1
        usage.total_usd += billed_usd
        usage.events.append(
            {**event, "step_number": usage.steps, "proxy_billed_usd": str(billed_usd)}
        )
        return usage

    def get_summary(self, run_id: str) -> dict:
        usage = self._get(run_id)
        return {
            "run_id": run_id,
            "steps": usage.steps,
            "total_usd": str(usage.total_usd),
            "events": list(usage.events),
        }
