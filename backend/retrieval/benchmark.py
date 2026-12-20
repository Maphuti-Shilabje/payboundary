import json
import os
from datetime import date
from pathlib import Path
from typing import Any

import psycopg

from backend.retrieval.retriever import HybridPolicyRetriever
from evals.runner import load_cases


def _case_query(case: dict[str, Any]) -> str:
    if case["category"] == "multi_hop_temporal_policy":
        return str(case["input"]["text"])
    return str(case.get("label") or case["input"].get("text", ""))


def run_benchmark(conn: psycopg.Connection, *, top_k: int = 5) -> dict[str, Any]:
    cases = [
        c for c in load_cases("all") if c.get("expected", {}).get("required_chunk_ids")
    ]
    retriever = HybridPolicyRetriever(conn)

    def eval_mode(mode: str, apply_temporal: bool) -> dict[str, Any]:
        total_required = 0
        total_found = 0
        misses: list[dict[str, Any]] = []
        for case in cases:
            req = list(case["expected"]["required_chunk_ids"])
            inc_date = date.fromisoformat(case["incident_date"])
            hits = retriever.search(
                _case_query(case),
                tenant_id=case["tenant_id"],
                incident_date=inc_date,
                top_k=top_k,
                mode=mode,  # type: ignore[arg-type]
                apply_temporal_filter=apply_temporal,
            )
            hit_ids = [h.chunk_id for h in hits]
            found = sum(1 for cid in req if cid in hit_ids)
            total_required += len(req)
            total_found += found
            if found < len(req):
                misses.append(
                    {
                        "case_id": case["case_id"],
                        "required": req,
                        "returned": hit_ids,
                    }
                )
        recall = (total_found / total_required * 100.0) if total_required else 0.0
        return {
            "mode": mode,
            "temporal_filter": apply_temporal,
            "total_cases": len(cases),
            "required_chunks": total_required,
            "found_chunks": total_found,
            "recall_at_5_pct": round(recall, 2),
            "misses": misses,
        }

    hybrid = eval_mode("hybrid", True)
    dense_only = eval_mode("dense_only", False)
    return {
        "hybrid": hybrid,
        "dense_only_baseline": dense_only,
        "recall_delta_pp": round(hybrid["recall_at_5_pct"] - dense_only["recall_at_5_pct"], 2),
    }


def main() -> None:
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        raise SystemExit("DATABASE_URL is not set")
    with psycopg.connect(db_url) as conn:
        summary = run_benchmark(conn)
    out = Path("evals/results/rag_recall.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
