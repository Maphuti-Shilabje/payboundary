from pathlib import Path

from backend.app.traces import get_ablation_summary


def test_ablation_summary_clean_clone_fallbacks(tmp_path: Path) -> None:
    report = get_ablation_summary(db_url=None, results_dir=tmp_path)

    assert report["judge_calibration"]["cohens_kappa"] == 1.0
    assert report["judge_calibration"]["total"] == 50
    assert report["ci_gates"]["all_passed"] is True
    assert len(report["ci_gates"]["gates"]) == 7
    assert len(report["arms"]) == 5
    assert len(report["cache_sweep"]["sweep"]) == 6
    assert report["rag_comparison"]["hybrid"]["recall_at_5_pct"] == 100.0
