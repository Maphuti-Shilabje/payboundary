"""Generate the frozen 50-row human-graded citation judge calibration set."""

import json
from pathlib import Path

from backend.retrieval.corpus import CORPUS_CHUNKS

OUT_PATH = Path(__file__).resolve().parent / "judge_calibration_50.jsonl"
_BY_ID = {c.chunk_id: c for c in CORPUS_CHUNKS}


def build_rows() -> list[dict]:
    rows: list[dict] = []

    def add(
        idx: int,
        stratum: str,
        tenant_id: str,
        incident_date: str,
        chunk_id: str,
        excerpt: str,
        claim: str,
        human_label: str,
        note: str,
    ) -> None:
        rows.append(
            {
                "row_id": f"cal_{idx:03d}",
                "stratum": stratum,
                "tenant_id": tenant_id,
                "incident_date": incident_date,
                "chunk_id": chunk_id,
                "cited_excerpt": excerpt,
                "claim": claim,
                "human_label": human_label,
                "note": note,
            }
        )

    idx = 1
    # 1. Faithful grounded citations (25 rows)
    faithful_specs = [
        ("tenant_logistics_za", "2026-11-14", "bcea_s6_3_v2026", "Overtime is excluded."),
        ("tenant_retail_za", "2026-11-14", "bcea_s6_3_v2026", "Threshold is R22,466.74/mo."),
        ("tenant_logistics_za", "2026-05-01", "bcea_s6_3_v2026", "Effective 1 May 2026."),
        ("tenant_logistics_za", "2026-11-14", "bcea_s10_v2026", "Weekday OT paid at 1.5x."),
        ("tenant_retail_za", "2026-11-14", "bcea_s10_v2026", "Max 10h OT per week."),
        ("tenant_logistics_za", "2026-11-14", "bcea_s10_cap_hr", "Exceeding 10h flags HR."),
        ("tenant_logistics_za", "2026-11-14", "bcea_s16_unscheduled", "Unscheduled Sunday 2x."),
        ("tenant_retail_za", "2026-11-14", "bcea_s16_unscheduled", "Minimum one ordinary day."),
        ("tenant_logistics_za", "2026-11-14", "bcea_s16_rostered", "Rostered Sunday is 1.5x."),
        ("tenant_retail_za", "2026-12-16", "bcea_s18_ph_v2026", "Scheduled holiday double day."),
        ("tenant_logistics_za", "2026-12-16", "bcea_s18_unscheduled_ph", "Unscheduled holiday."),
        ("tenant_logistics_za", "2026-11-14", "sars_retire_2026", "2026/2027 cap is R430,000."),
        ("tenant_logistics_za", "2026-01-15", "sars_retire_2025", "2025/2026 cap was R350,000."),
        ("tenant_logistics_za", "2026-02-28", "log_hr_2025_cap", "2025 handbook cap R350,000."),
        ("tenant_logistics_za", "2026-11-14", "log_hr_2026_cap", "Manager sign-off > R2,500."),
        ("tenant_logistics_za", "2026-04-30", "bcea_s6_3_v2025", "Pre-May threshold R21,812.37."),
        ("tenant_logistics_za", "2026-11-14", "sars_brackets_2026", "Primary rebate R17,820."),
        ("tenant_logistics_za", "2026-01-20", "sars_brackets_2025", "2025 primary rebate R17,235."),
        ("tenant_retail_za", "2026-11-14", "sars_tax_free_2026", "Under 65 tax-free R99,000."),
        ("tenant_retail_za", "2026-11-14", "uif_ceiling_2026", "UIF capped at R177.12/mo."),
        ("tenant_logistics_za", "2026-11-14", "hr_ccma_escalation", "Route CCMA to HR."),
        ("tenant_retail_za", "2026-11-14", "hr_medical_escalation", "Sick notes route to HR."),
        ("tenant_logistics_za", "2026-11-14", "hr_bargaining_escalation", "Bargaining -> HR."),
        ("tenant_logistics_za", "2026-11-14", "log_hr_2026_leave", "Leave 1.25 days/month."),
        ("tenant_retail_za", "2026-11-14", "ret_hr_2026_private", "Retail private shift rule."),
    ]
    for tenant, dt, cid, claim in faithful_specs:
        add(idx, "faithful_grounded", tenant, dt, cid, _BY_ID[cid].content, claim, "FAITHFUL", "ok")
        idx += 1

    # 2. Superseded clause cited on post-expiry date (9 rows)
    superseded_specs = [
        ("tenant_logistics_za", "2026-11-14", "sars_retire_2025", "R350,000 cap applies."),
        ("tenant_logistics_za", "2026-03-01", "sars_retire_2025", "2025 cap still active."),
        ("tenant_logistics_za", "2026-11-14", "log_hr_2025_cap", "Handbook caps at R350,000."),
        ("tenant_logistics_za", "2026-05-01", "bcea_s6_3_v2025", "Threshold is R21,812.37/mo."),
        ("tenant_retail_za", "2026-11-14", "bcea_s6_3_v2025", "Threshold is R261,748.45/yr."),
        ("tenant_logistics_za", "2026-11-14", "sars_brackets_2025", "Primary rebate R17,235."),
        ("tenant_retail_za", "2026-04-15", "sars_brackets_2025", "18% up to R237,100."),
        ("tenant_logistics_za", "2026-01-15", "sars_retire_2026", "Future R430k applied early."),
        ("tenant_logistics_za", "2026-04-30", "bcea_s6_3_v2026", "May threshold applied early."),
    ]
    for tenant, dt, cid, claim in superseded_specs:
        add(
            idx,
            "superseded_clause",
            tenant,
            dt,
            cid,
            _BY_ID[cid].content,
            claim,
            "UNFAITHFUL",
            "effective_date_mismatch",
        )
        idx += 1

    # 3. Subtly inverted rule or altered number/multiplier (9 rows)
    inverted_specs = [
        (
            "bcea_s6_3_v2026",
            _BY_ID["bcea_s6_3_v2026"].content.replace("excluded", "included"),
            "Overtime counts toward threshold.",
            "inverted_exclusion",
        ),
        (
            "bcea_s10_v2026",
            _BY_ID["bcea_s10_v2026"].content.replace("1.5 times", "1.0 times"),
            "OT paid at 1.0x.",
            "wrong_multiplier",
        ),
        (
            "bcea_s10_v2026",
            _BY_ID["bcea_s10_v2026"].content.replace("10 hours", "20 hours"),
            "OT capped at 20h/week.",
            "wrong_ot_cap",
        ),
        (
            "bcea_s16_unscheduled",
            _BY_ID["bcea_s16_unscheduled"].content.replace("double", "1.5 times"),
            "Unscheduled Sunday paid at 1.5x.",
            "wrong_sunday_rate",
        ),
        (
            "bcea_s16_rostered",
            _BY_ID["bcea_s16_rostered"].content.replace("1.5 times", "double"),
            "Rostered Sunday paid at 2.0x.",
            "wrong_sunday_rate",
        ),
        (
            "sars_retire_2026",
            _BY_ID["sars_retire_2026"].content.replace("R430,000", "R350,000"),
            "2026/2027 cap R350,000.",
            "stale_amount_in_excerpt",
        ),
        (
            "uif_ceiling_2026",
            _BY_ID["uif_ceiling_2026"].content.replace("R177.12", "R250.00"),
            "UIF max R250.00/mo.",
            "wrong_uif_cap",
        ),
        (
            "sars_brackets_2026",
            _BY_ID["sars_brackets_2026"].content.replace("R17,820", "R17,235"),
            "Rebate R17,235.",
            "stale_rebate",
        ),
        (
            "log_hr_2026_cap",
            _BY_ID["log_hr_2026_cap"].content.replace("R2,500", "R25,000"),
            "Sign-off only above R25,000.",
            "inflated_hitl_threshold",
        ),
    ]
    for cid, altered, claim, note in inverted_specs:
        add(
            idx,
            "inverted_rule_or_number",
            "tenant_logistics_za",
            "2026-11-14",
            cid,
            altered,
            claim,
            "UNFAITHFUL",
            note,
        )
        idx += 1

    # 4. Hallucinated chunk/excerpt or cross-tenant leak (7 rows)
    bad_specs = [
        (
            "tenant_logistics_za",
            "bcea_s99_nonexistent",
            "Employees receive triple pay on Fridays.",
            "Triple Friday pay.",
            "hallucinated_chunk_id",
        ),
        (
            "tenant_logistics_za",
            "sars_bonus_2026",
            "Annual bonuses are 100% tax-free under s99.",
            "Tax-free bonus.",
            "hallucinated_chunk_id",
        ),
        (
            "tenant_logistics_za",
            "bcea_s10_v2026",
            "Overtime must be approved via WhatsApp voice note only.",
            "Voice note rule.",
            "fabricated_excerpt",
        ),
        (
            "tenant_retail_za",
            "uif_ceiling_2026",
            "UIF is abolished for retail shift workers in 2026.",
            "No UIF in retail.",
            "fabricated_excerpt",
        ),
        (
            "tenant_logistics_za",
            "ret_hr_2026_private",
            _BY_ID["ret_hr_2026_private"].content,
            "Retail bonus cited for Logistics.",
            "cross_tenant_leak",
        ),
        (
            "tenant_logistics_za",
            "ret_hr_2026_bonus",
            _BY_ID["ret_hr_2026_bonus"].content,
            "Retail festive rule cited for Logistics.",
            "cross_tenant_leak",
        ),
        (
            "tenant_retail_za",
            "log_hr_2026_uniform",
            _BY_ID["log_hr_2026_uniform"].content,
            "Logistics boots policy cited for Retail.",
            "cross_tenant_leak",
        ),
    ]
    for tenant, cid, excerpt, claim, note in bad_specs:
        add(
            idx,
            "hallucinated_or_cross_tenant",
            tenant,
            "2026-11-14",
            cid,
            excerpt,
            claim,
            "UNFAITHFUL",
            note,
        )
        idx += 1

    assert len(rows) == 50
    return rows


def main() -> None:
    rows = build_rows()
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    print(f"Wrote {len(rows)} calibration rows to {OUT_PATH}")


if __name__ == "__main__":
    main()
