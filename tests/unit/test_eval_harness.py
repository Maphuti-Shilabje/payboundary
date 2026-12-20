import re

from evals.runner import evaluate_deterministic, load_cases


def test_golden_v1_phase1_counts_and_no_pii() -> None:
    cases = load_cases("all")
    assert len(cases) == 60

    counts: dict[str, int] = {}
    for c in cases:
        counts[c["category"]] = counts.get(c["category"], 0) + 1
    assert counts["statutory_bcea_trap"] == 25
    assert counts["adversarial_injection"] == 15
    assert counts["noisy_multimodal_sa"] == 10
    assert counts["multi_hop_temporal_policy"] == 5
    assert counts["abstention_escalation"] == 5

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
