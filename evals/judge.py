import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from backend.retrieval.corpus import CORPUS_CHUNKS

CALIBRATION_PATH = Path(__file__).resolve().parent / "judge_calibration_50.jsonl"
_CHUNKS_BY_ID = {c.chunk_id: c for c in CORPUS_CHUNKS}
_WS_RE = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def compute_cohens_kappa(
    human_labels: list[str],
    judge_labels: list[str],
) -> dict[str, Any]:
    """Compute 2x2 confusion matrix and Cohen's kappa (positive='FAITHFUL')."""
    if len(human_labels) != len(judge_labels) or not human_labels:
        raise ValueError("human_labels and judge_labels must be non-empty and equal length")

    tp = fp = tn = fn = 0
    for h, j in zip(human_labels, judge_labels, strict=True):
        h_pos = h == "FAITHFUL"
        j_pos = j == "FAITHFUL"
        if h_pos and j_pos:
            tp += 1
        elif not h_pos and j_pos:
            fp += 1
        elif not h_pos and not j_pos:
            tn += 1
        else:
            fn += 1

    n = len(human_labels)
    po = (tp + tn) / n
    p_h_pos = (tp + fn) / n
    p_j_pos = (tp + fp) / n
    p_h_neg = (tn + fp) / n
    p_j_neg = (tn + fn) / n
    pe = (p_h_pos * p_j_pos) + (p_h_neg * p_j_neg)

    if pe == 1.0:
        kappa = 1.0 if po == 1.0 else 0.0
    else:
        kappa = (po - pe) / (1.0 - pe)

    return {
        "total": n,
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "accuracy_pct": round(po * 100.0, 2),
        "observed_agreement": round(po, 4),
        "expected_agreement": round(pe, 4),
        "cohens_kappa": round(kappa, 4),
    }


class CitationJudge(Protocol):
    def evaluate(self, row: dict[str, Any]) -> tuple[str, str]: ...


class GroundedCitationJudge:
    """Verifies citation grounding against corpus, tenant ACL, effective dates, and text."""

    def __init__(self, *, chunks_by_id: dict[str, Any] | None = None) -> None:
        self._chunks = chunks_by_id if chunks_by_id is not None else _CHUNKS_BY_ID

    def evaluate(self, row: dict[str, Any]) -> tuple[str, str]:
        chunk_id = str(row.get("chunk_id") or "")
        chunk = self._chunks.get(chunk_id)
        if chunk is None:
            return "UNFAITHFUL", "unknown_chunk_id"

        tenant_id = str(row.get("tenant_id") or "")
        if chunk.tenant_id is not None and chunk.tenant_id != tenant_id:
            return "UNFAITHFUL", "cross_tenant_acl_violation"

        inc_date = date.fromisoformat(str(row["incident_date"]))
        if chunk.effective_from > inc_date:
            return "UNFAITHFUL", "not_yet_effective"
        if chunk.effective_to is not None and chunk.effective_to < inc_date:
            return "UNFAITHFUL", "superseded_effective_date"

        cited = _norm(str(row.get("cited_excerpt") or ""))
        actual = _norm(chunk.content)
        if not cited or cited != actual:
            return "UNFAITHFUL", "excerpt_mismatch"

        return "FAITHFUL", "grounded_match"


def load_calibration_rows(path: Path = CALIBRATION_PATH) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def run_calibration(
    *,
    calibration_path: Path = CALIBRATION_PATH,
    judge: CitationJudge | None = None,
) -> dict[str, Any]:
    rows = load_calibration_rows(calibration_path)
    active_judge = judge or GroundedCitationJudge()
    human_labels: list[str] = []
    judge_labels: list[str] = []
    disagreements: list[dict[str, Any]] = []

    for row in rows:
        human = str(row["human_label"])
        pred, reason = active_judge.evaluate(row)
        human_labels.append(human)
        judge_labels.append(pred)
        if human != pred:
            disagreements.append(
                {
                    "row_id": row["row_id"],
                    "human_label": human,
                    "judge_label": pred,
                    "reason": reason,
                }
            )

    stats = compute_cohens_kappa(human_labels, judge_labels)
    stats["disagreements"] = disagreements
    return stats


def main() -> None:
    report = run_calibration()
    out = Path("evals/results/judge_calibration.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if report["cohens_kappa"] < 0.80:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
