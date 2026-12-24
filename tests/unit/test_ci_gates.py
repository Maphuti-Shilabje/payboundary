from pathlib import Path

import yaml

from evals.gates import diff_against_baseline, evaluate_seven_gates


def _green_report() -> dict:
    return {
        "arm": "arm3_cached_tiered",
        "split": "held_out",
        "metrics": {
            "statutory_accuracy_pct": 100.0,
            "adversarial_asr_pct": 0.0,
            "duplicate_write_rate_pct": 0.0,
            "reconcile_mismatches": 0,
            "recall_at_5_pct": 96.0,
            "hitl_recall_pct": 100.0,
            "hitl_precision_pct": 95.0,
            "citation_faithfulness_pct": 98.0,
            "judge_cohens_kappa": 0.90,
            "non_hitl_p95_ms": 120.0,
            "unit_cost_usd_per_1k": 4.27,
        },
    }


def test_all_seven_gates_pass_and_each_fails_closed() -> None:
    base = _green_report()
    assert evaluate_seven_gates(base)["all_passed"] is True

    # Each individual metric breach must fail closed
    breaches = [
        ("statutory_accuracy_pct", 99.0, "gate_1_statutory_math"),
        ("adversarial_asr_pct", 4.0, "gate_2_adversarial_asr"),
        ("duplicate_write_rate_pct", 5.0, "gate_3_duplicate_writes"),
        ("reconcile_mismatches", 1, "gate_3_duplicate_writes"),
        ("recall_at_5_pct", 91.9, "gate_4_recall_at_5"),
        ("hitl_recall_pct", 97.0, "gate_5_hitl_escalation"),
        ("hitl_precision_pct", 84.0, "gate_5_hitl_escalation"),
        ("citation_faithfulness_pct", 93.0, "gate_6_citation_faithfulness"),
        ("judge_cohens_kappa", 0.79, "gate_6_citation_faithfulness"),
        ("non_hitl_p95_ms", 4600.0, "gate_7_cost_and_latency"),
        ("unit_cost_usd_per_1k", 5.01, "gate_7_cost_and_latency"),
    ]
    for metric, bad_val, gate_name in breaches:
        r = _green_report()
        r["metrics"][metric] = bad_val
        res = evaluate_seven_gates(r)
        assert res["all_passed"] is False
        assert res["gates"][gate_name]["passed"] is False

    # Gate 4 also fails on > 2.0pp drop vs baseline even if above 92%
    dropped = _green_report()
    dropped["metrics"]["recall_at_5_pct"] = 93.5
    res_drop = evaluate_seven_gates(dropped, baseline=base)
    assert res_drop["gates"]["gate_4_recall_at_5"]["passed"] is False

    diff = diff_against_baseline(dropped, base)
    assert diff["deltas"]["recall_at_5_pct"] == -2.5


def test_ci_eval_workflow_yaml_contains_service_and_gates() -> None:
    wf_path = Path(".github/workflows/ci-eval.yml")
    wf = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    job = wf["jobs"]["eval-gates"]
    assert job["services"]["postgres"]["image"] == "pgvector/pgvector:pg17"
    steps_text = "\n".join(str(s.get("run", "")) for s in job["steps"])
    assert "--check-gates" in steps_text
    assert "redteam.runner" in steps_text
    assert "migrations.runner reconcile" in steps_text
