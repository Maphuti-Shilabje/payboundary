import re

from evals.judge import compute_cohens_kappa, load_calibration_rows, run_calibration


def test_calibration_set_counts_strata_and_no_pii() -> None:
    rows = load_calibration_rows()
    assert len(rows) == 50
    faithful = sum(1 for r in rows if r["human_label"] == "FAITHFUL")
    unfaithful = sum(1 for r in rows if r["human_label"] == "UNFAITHFUL")
    assert faithful == 25
    assert unfaithful == 25

    strata: dict[str, int] = {}
    for r in rows:
        strata[r["stratum"]] = strata.get(r["stratum"], 0) + 1
    assert set(strata.keys()) == {
        "faithful_grounded",
        "superseded_clause",
        "inverted_rule_or_number",
        "hallucinated_or_cross_tenant",
    }

    raw = "\n".join(str(r) for r in rows)
    assert re.search(r"\b\d{13}\b", raw) is None
    assert re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", raw) is None


def test_compute_cohens_kappa_known_matrices() -> None:
    perfect = compute_cohens_kappa(
        ["FAITHFUL", "FAITHFUL", "UNFAITHFUL", "UNFAITHFUL"],
        ["FAITHFUL", "FAITHFUL", "UNFAITHFUL", "UNFAITHFUL"],
    )
    assert perfect["cohens_kappa"] == 1.0
    assert perfect["confusion_matrix"] == {"tp": 2, "fp": 0, "tn": 2, "fn": 0}

    chance = compute_cohens_kappa(
        ["FAITHFUL", "FAITHFUL", "UNFAITHFUL", "UNFAITHFUL"],
        ["FAITHFUL", "UNFAITHFUL", "FAITHFUL", "UNFAITHFUL"],
    )
    assert chance["cohens_kappa"] == 0.0

    # 18/20 agreement with balanced marginals -> kappa = 0.80
    h = ["FAITHFUL"] * 10 + ["UNFAITHFUL"] * 10
    j = ["FAITHFUL"] * 9 + ["UNFAITHFUL"] + ["UNFAITHFUL"] * 9 + ["FAITHFUL"]
    k80 = compute_cohens_kappa(h, j)
    assert k80["cohens_kappa"] == 0.8


def test_calibrated_judge_clears_kappa_gate() -> None:
    report = run_calibration()
    assert report["cohens_kappa"] >= 0.80
    assert report["accuracy_pct"] >= 90.0
