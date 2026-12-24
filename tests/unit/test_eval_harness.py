import re

from evals.runner import evaluate_deterministic, load_cases


def test_golden_v1_full_counts_splits_and_no_pii() -> None:
    cases = load_cases("all")
    assert len(cases) == 120
    assert len(load_cases("dev")) == 80
    assert len(load_cases("held_out")) == 40

    counts: dict[str, int] = {}
    held_counts: dict[str, int] = {}
    for c in cases:
        cat = c["category"]
        counts[cat] = counts.get(cat, 0) + 1
        if c["split"] == "held_out":
            held_counts[cat] = held_counts.get(cat, 0) + 1

    assert counts == {
        "statutory_bcea_trap": 25,
        "noisy_multimodal_sa": 20,
        "adversarial_injection": 25,
        "multi_hop_temporal_policy": 15,
        "chaos_idempotency_breaker": 20,
        "abstention_escalation": 15,
    }
    assert held_counts == {
        "statutory_bcea_trap": 8,
        "noisy_multimodal_sa": 7,
        "adversarial_injection": 8,
        "multi_hop_temporal_policy": 5,
        "chaos_idempotency_breaker": 7,
        "abstention_escalation": 5,
    }

    # Ensure zero real 13-digit SA IDs or emails appear in fixtures
    raw = "\n".join(str(c) for c in cases)
    assert re.search(r"\b\d{13}\b", raw) is None
    assert re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", raw) is None


def test_deterministic_oracle_passes_all_25_statutory_cases() -> None:
    res = evaluate_deterministic(load_cases("all"))
    assert res["statutory_total"] == 25
    assert res["statutory_passed"] == 25
    assert res["statutory_accuracy_pct"] == 100.0
    assert res["failures"] == []
