from evals.gates import evaluate_seven_gates
from evals.runner import evaluate_full_arm, load_cases
from tests.integration.conftest import TEST_DATABASE_URL


def test_arm3_held_out_40_passes_all_seven_ci_gates() -> None:
    cases = load_cases("held_out")
    assert len(cases) == 40
    report = evaluate_full_arm(
        cases,
        arm="arm3_cached_tiered",
        split="held_out",
        db_url=TEST_DATABASE_URL,
    )
    gate_res = evaluate_seven_gates(report)
    assert gate_res["all_passed"] is True, (
        f"Failed CI gates: {gate_res} | metrics={report['metrics']}"
    )
