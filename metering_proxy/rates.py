from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

ONE_MILLION = Decimal("1000000")
USD_QUANT = Decimal("0.00000001")
ZERO = Decimal("0")


@dataclass(frozen=True)
class ModelRate:
    provider: str
    model: str
    fresh_input_per_m: Decimal
    output_per_m: Decimal
    cache_read_per_m: Decimal = ZERO
    cache_write_per_m: Decimal = ZERO


RATE_CARD: dict[str, ModelRate] = {
    "claude-opus-5.5": ModelRate(
        provider="anthropic",
        model="claude-opus-5.5",
        fresh_input_per_m=Decimal("4.00"),
        output_per_m=Decimal("20.00"),
    ),
    "claude-sonnet-5.5": ModelRate(
        provider="anthropic",
        model="claude-sonnet-5.5",
        fresh_input_per_m=Decimal("2.00"),
        output_per_m=Decimal("10.00"),
        cache_read_per_m=Decimal("0.10"),
        cache_write_per_m=Decimal("2.50"),
    ),
    "claude-haiku-5.5": ModelRate(
        provider="anthropic",
        model="claude-haiku-5.5",
        fresh_input_per_m=Decimal("0.10"),
        output_per_m=Decimal("0.50"),
        cache_read_per_m=Decimal("0.01"),
        cache_write_per_m=Decimal("0.125"),
    ),
    "llama-4-scout": ModelRate(
        provider="groq",
        model="llama-4-scout",
        fresh_input_per_m=Decimal("0.11"),
        output_per_m=Decimal("0.34"),
    ),
    "meta-llama/llama-4-scout-17b-16e-instruct": ModelRate(
        provider="groq",
        model="meta-llama/llama-4-scout-17b-16e-instruct",
        fresh_input_per_m=Decimal("0.11"),
        output_per_m=Decimal("0.34"),
    ),
    "llama-3.3-70b-versatile": ModelRate(
        provider="groq",
        model="llama-3.3-70b-versatile",
        fresh_input_per_m=Decimal("0.59"),
        output_per_m=Decimal("0.79"),
    ),
    "llama-3.1-8b-instant": ModelRate(
        provider="groq",
        model="llama-3.1-8b-instant",
        fresh_input_per_m=Decimal("0.05"),
        output_per_m=Decimal("0.08"),
    ),
}


def compute_cost_usd(
    model: str,
    *,
    fresh_input_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    output_tokens: int = 0,
) -> Decimal:
    rate = RATE_CARD.get(model)
    if rate is None:
        raise KeyError(f"Unknown model rate card entry: {model}")

    total = (
        Decimal(fresh_input_tokens) * rate.fresh_input_per_m
        + Decimal(cache_read_tokens) * rate.cache_read_per_m
        + Decimal(cache_write_tokens) * rate.cache_write_per_m
        + Decimal(output_tokens) * rate.output_per_m
    ) / ONE_MILLION
    return total.quantize(USD_QUANT, rounding=ROUND_HALF_UP)
