import argparse
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from engine import AgeBand, PayrollInput, PayslipSnapshot, compute_payroll_diff

GOLDEN_PATH = Path(__file__).resolve().parent / "golden_v1.jsonl"
TOLERANCE = Decimal("0.01")


def load_cases(split: str = "all", path: Path = GOLDEN_PATH) -> list[dict]:
    cases = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    if split == "all":
        return cases
    return [c for c in cases if c.get("split") == split]


def evaluate_deterministic(cases: list[dict]) -> dict:
    stat_cases = [c for c in cases if c["category"] == "statutory_bcea_trap"]
    passed = 0
    failures: list[dict] = []

    for case in stat_cases:
        data = case["input"]
        rec_raw = data.get("recorded")
        recorded = (
            PayslipSnapshot(
                base_pay=Decimal(rec_raw["base_pay"]),
                overtime_pay=Decimal(rec_raw["overtime_pay"]),
                sunday_holiday_pay=Decimal(rec_raw["sunday_holiday_pay"]),
                gross_pay=Decimal(rec_raw["gross_pay"]),
                paye=Decimal(rec_raw["paye"]),
                uif=Decimal(rec_raw["uif"]),
                net_pay=Decimal(rec_raw["net_pay"]),
            )
            if rec_raw
            else None
        )
        inp = PayrollInput(
            employee_id=data["employee_id"],
            incident_date=date.fromisoformat(case["incident_date"]),
            monthly_base_salary=Decimal(data["monthly_base_salary"]),
            ordinary_monthly_hours=Decimal(data["ordinary_monthly_hours"]),
            age_band=AgeBand(data["age_band"]),
            weekday_ot_hours=Decimal(data["weekday_ot_hours"]),
            max_weekly_ot_hours=Decimal(data["max_weekly_ot_hours"]),
            unscheduled_sunday_hours=Decimal(data["unscheduled_sunday_hours"]),
            rostered_sunday_hours=Decimal(data["rostered_sunday_hours"]),
            public_holiday_hours=Decimal(data["public_holiday_hours"]),
            public_holiday_ordinarily_worked=bool(data["public_holiday_ordinarily_worked"]),
            retirement_contrib_monthly=Decimal(data["retirement_contrib_monthly"]),
        )
        res = compute_payroll_diff(inp, recorded=recorded)
        exp = case["expected"]

        checks = {
            "bcea_eligible": res.bcea_eligible == exp["bcea_eligible"],
            "gross_pay": abs(res.gross_pay - Decimal(exp["gross_pay"])) <= TOLERANCE,
            "paye": abs(res.paye - Decimal(exp["paye"])) <= TOLERANCE,
            "uif": abs(res.uif - Decimal(exp["uif"])) <= TOLERANCE,
            "net_pay": abs(res.net_pay - Decimal(exp["net_pay"])) <= TOLERANCE,
            "adjustment_delta": abs(res.adjustment_delta - Decimal(exp["adjustment_delta"]))
            <= TOLERANCE,
            "requires_hitl": res.requires_hitl == exp["requires_hitl"],
        }
        if all(checks.values()):
            passed += 1
        else:
            failures.append({"case_id": case["case_id"], "checks": checks})

    counts: dict[str, int] = {}
    for c in cases:
        counts[c["category"]] = counts.get(c["category"], 0) + 1

    total_stat = len(stat_cases)
    accuracy = (passed / total_stat * 100.0) if total_stat else 0.0
    return {
        "arm": "deterministic",
        "total_cases": len(cases),
        "category_counts": counts,
        "statutory_total": total_stat,
        "statutory_passed": passed,
        "statutory_accuracy_pct": round(accuracy, 2),
        "failures": failures,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="PayBoundary golden eval runner")
    parser.add_argument("--split", choices=["dev", "held_out", "all"], default="all")
    parser.add_argument(
        "--arm", choices=["deterministic", "arm1a_opus", "arm1b_sonnet"], default="deterministic"
    )
    parser.add_argument("--out", default="evals/results/latest.json")
    args = parser.parse_args()

    cases = load_cases(args.split)
    if args.arm == "deterministic":
        result = evaluate_deterministic(cases)
    else:
        raise SystemExit(
            f"Live arm '{args.arm}' needs ANTHROPIC_API_KEY and a running metering_proxy."
        )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    if result["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
