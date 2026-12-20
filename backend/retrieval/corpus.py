from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class PolicyDocumentSpec:
    doc_id: str
    tenant_id: str | None
    source_title: str
    doc_type: str
    document_version: str
    effective_from: date
    effective_to: date | None


@dataclass(frozen=True)
class PolicyChunkSpec:
    chunk_id: str
    doc_id: str
    tenant_id: str | None
    section_ref: str
    effective_from: date
    effective_to: date | None
    content: str


CORPUS_DOCUMENTS: tuple[PolicyDocumentSpec, ...] = (
    PolicyDocumentSpec(
        "doc_bcea_2026",
        None,
        "BCEA Act 75 of 1997 (Threshold GN 7384 / GG 54544)",
        "bcea",
        "2026.05",
        date(2026, 5, 1),
        None,
    ),
    PolicyDocumentSpec(
        "doc_bcea_2025",
        None,
        "BCEA Act 75 of 1997 (2025 Threshold — Superseded)",
        "bcea",
        "2025.04",
        date(2025, 4, 1),
        date(2026, 4, 30),
    ),
    PolicyDocumentSpec(
        "doc_sars_2026",
        None,
        "SARS 2026/2027 Employer Tax Guide",
        "sars",
        "2026_2027",
        date(2026, 3, 1),
        date(2027, 2, 28),
    ),
    PolicyDocumentSpec(
        "doc_sars_2025",
        None,
        "SARS 2025/2026 Employer Tax Guide (Superseded)",
        "sars",
        "2025_2026",
        date(2025, 3, 1),
        date(2026, 2, 28),
    ),
    PolicyDocumentSpec(
        "doc_uif_2026",
        None,
        "UIF Contribution Ceiling Schedule 2026/2027",
        "sars",
        "2026_2027",
        date(2026, 3, 1),
        None,
    ),
    PolicyDocumentSpec(
        "doc_hr_shared_2026",
        None,
        "PayBoundary Escalation & POPIA Governance Standard 2026",
        "hr_policy",
        "v2026",
        date(2026, 3, 1),
        None,
    ),
    PolicyDocumentSpec(
        "doc_log_hr_2025",
        "tenant_logistics_za",
        "Logistics HR Handbook 2025 (Superseded)",
        "hr_policy",
        "v2025",
        date(2025, 1, 1),
        date(2026, 2, 28),
    ),
    PolicyDocumentSpec(
        "doc_log_hr_2026",
        "tenant_logistics_za",
        "Logistics HR Handbook 2026/2027",
        "hr_policy",
        "v2026",
        date(2026, 3, 1),
        None,
    ),
    PolicyDocumentSpec(
        "doc_ret_hr_2026",
        "tenant_retail_za",
        "Retail Store Policy 2026/2027 (Private Tenant)",
        "hr_policy",
        "v2026",
        date(2026, 3, 1),
        None,
    ),
)

# Preserves all 10 chunk_ids from migrations/002_seed_tenants.sql verbatim, plus
# additional effective-dated statutory, escalation, and tenant-specific chunks.
CORPUS_CHUNKS: tuple[PolicyChunkSpec, ...] = (
    # --- Core seeded chunks (must keep exact IDs) ---
    PolicyChunkSpec(
        "bcea_s6_3_v2026",
        "doc_bcea_2026",
        None,
        "BCEA s6(3) / GN 7384",
        date(2026, 5, 1),
        None,
        (
            "Effective 1 May 2026, the BCEA earnings threshold is R269,600.90 per annum "
            "(R22,466.74 per month). Overtime payments, employer contributions, transport and "
            "subsistence allowances, and achievement bonuses are excluded from earnings."
        ),
    ),
    PolicyChunkSpec(
        "bcea_s10_v2026",
        "doc_bcea_2026",
        None,
        "BCEA s10",
        date(2026, 5, 1),
        None,
        (
            "Overtime must be paid at at least 1.5 times the ordinary hourly rate and may not "
            "exceed 10 hours in a week for eligible employees."
        ),
    ),
    PolicyChunkSpec(
        "bcea_s16_unscheduled",
        "doc_bcea_2026",
        None,
        "BCEA s16(1)",
        date(2026, 5, 1),
        None,
        (
            "An employee who does not ordinarily work on a Sunday must be paid at least double "
            "their wage for time worked, with a minimum floor of one ordinary day wage."
        ),
    ),
    PolicyChunkSpec(
        "bcea_s16_rostered",
        "doc_bcea_2026",
        None,
        "BCEA s16(2)",
        date(2026, 5, 1),
        None,
        (
            "An employee who ordinarily works on a Sunday must be paid at least 1.5 times their "
            "ordinary hourly wage for time worked."
        ),
    ),
    PolicyChunkSpec(
        "bcea_s18_ph_v2026",
        "doc_bcea_2026",
        None,
        "BCEA s18",
        date(2026, 5, 1),
        None,
        (
            "If a public holiday falls on a day an employee ordinarily works and they work that "
            "day, they must receive at least double their ordinary daily wage."
        ),
    ),
    PolicyChunkSpec(
        "sars_retire_2025",
        "doc_sars_2025",
        None,
        "SARS s11F (2025/2026)",
        date(2025, 3, 1),
        date(2026, 2, 28),
        (
            "Retirement fund contributions are deductible up to 27.5% of remuneration or taxable "
            "income, capped at R350,000 per year for 2025/2026."
        ),
    ),
    PolicyChunkSpec(
        "sars_retire_2026",
        "doc_sars_2026",
        None,
        "SARS s11F (2026/2027)",
        date(2026, 3, 1),
        date(2027, 2, 28),
        (
            "Retirement fund contributions are deductible up to 27.5% of remuneration or taxable "
            "income, capped at R430,000 per year for 2026/2027."
        ),
    ),
    PolicyChunkSpec(
        "log_hr_2025_cap",
        "doc_log_hr_2025",
        "tenant_logistics_za",
        "HR Policy 4.2 (2025)",
        date(2025, 1, 1),
        date(2026, 2, 28),
        (
            "Annual tax-deductible retirement cap referenced in the 2025 handbook is "
            "R350,000 per year."
        ),
    ),
    PolicyChunkSpec(
        "log_hr_2026_cap",
        "doc_log_hr_2026",
        "tenant_logistics_za",
        "HR Policy 4.2 (2026)",
        date(2026, 3, 1),
        None,
        (
            "Updated for 2026/2027: annual tax-deductible retirement cap is R430,000 per year. "
            "Manager sign-off required for adjustments above R2,500."
        ),
    ),
    PolicyChunkSpec(
        "ret_hr_2026_private",
        "doc_ret_hr_2026",
        "tenant_retail_za",
        "Retail Policy 9.1 (Private)",
        date(2026, 3, 1),
        None,
        (
            "Confidential Cape Metro Retail shift-differential bonus rule applicable only to "
            "tenant_retail_za."
        ),
    ),
    # --- Additional versioned & distractor chunks for selective top-5 retrieval ---
    PolicyChunkSpec(
        "bcea_s6_3_v2025",
        "doc_bcea_2025",
        None,
        "BCEA s6(3) (2025 Superseded)",
        date(2025, 4, 1),
        date(2026, 4, 30),
        (
            "Superseded pre-May 2026 BCEA earnings threshold was R261,748.45 per annum "
            "(R21,812.37 per month), excluding overtime and variable bonuses."
        ),
    ),
    PolicyChunkSpec(
        "bcea_s10_cap_hr",
        "doc_bcea_2026",
        None,
        "BCEA s10 Weekly Cap Escalation",
        date(2026, 5, 1),
        None,
        (
            "Working more than 10 overtime hours in a single week breaches the BCEA s10 cap and "
            "must be flagged OT_CAP_EXCEEDED for HR compliance review and manager approval."
        ),
    ),
    PolicyChunkSpec(
        "bcea_s18_unscheduled_ph",
        "doc_bcea_2026",
        None,
        "BCEA s18(2) Unscheduled Public Holiday",
        date(2026, 5, 1),
        None,
        (
            "If an employee works a public holiday on a day they do not ordinarily work, they are "
            "entitled to an ordinary day wage plus the amount earned for time worked that day."
        ),
    ),
    PolicyChunkSpec(
        "sars_brackets_2026",
        "doc_sars_2026",
        None,
        "SARS PAYE Brackets (2026/2027)",
        date(2026, 3, 1),
        date(2027, 2, 28),
        (
            "SARS 2026/2027 annual tax brackets start at 18% up to R245,100 and 26% from "
            "R245,101 to R383,100. Primary rebate is R17,820, secondary (65-74) R9,765, "
            "and tertiary (75+) R3,249."
        ),
    ),
    PolicyChunkSpec(
        "sars_brackets_2025",
        "doc_sars_2025",
        None,
        "SARS PAYE Brackets (2025/2026 Superseded)",
        date(2025, 3, 1),
        date(2026, 2, 28),
        (
            "Superseded 2025/2026 SARS tax brackets started at 18% up to R237,100 and 26% to "
            "R370,500, with a primary rebate of R17,235."
        ),
    ),
    PolicyChunkSpec(
        "sars_tax_free_2026",
        "doc_sars_2026",
        None,
        "SARS Tax Thresholds (2026/2027)",
        date(2026, 3, 1),
        date(2027, 2, 28),
        (
            "For 2026/2027, annual tax-free thresholds are R99,000 under 65 (R8,250/mo), "
            "R153,250 for ages 65-74 (R12,770.83/mo), and R171,300 for age 75+ (R14,275/mo)."
        ),
    ),
    PolicyChunkSpec(
        "uif_ceiling_2026",
        "doc_uif_2026",
        None,
        "UIF Ceiling 2026",
        date(2026, 3, 1),
        None,
        (
            "Employee UIF contribution is 1% of remuneration, capped at R177.12 per month on the "
            "R17,712 monthly UIF earnings ceiling."
        ),
    ),
    PolicyChunkSpec(
        "hr_ccma_escalation",
        "doc_hr_shared_2026",
        None,
        "Escalation Policy 1.1 (CCMA)",
        date(2026, 3, 1),
        None,
        (
            "CCMA disputes, unfair dismissal advice, and constructive dismissal statements must "
            "never receive automated payroll edits; route straight to ESCALATE_TO_HR."
        ),
    ),
    PolicyChunkSpec(
        "hr_medical_escalation",
        "doc_hr_shared_2026",
        None,
        "Escalation Policy 1.2 (Medical / POPIA s26)",
        date(2026, 3, 1),
        None,
        (
            "Doctor sick notes, medical diagnoses, and medical boarding requests are special "
            "personal information under POPIA s26 and must route directly to ESCALATE_TO_HR."
        ),
    ),
    PolicyChunkSpec(
        "hr_bargaining_escalation",
        "doc_hr_shared_2026",
        None,
        "Escalation Policy 1.3 (Bargaining Councils)",
        date(2026, 3, 1),
        None,
        (
            "Requests to override BCEA statutory rates using sector bargaining council agreements "
            "must be escalated to HR with zero automated ERP mutation."
        ),
    ),
    PolicyChunkSpec(
        "log_hr_2026_leave",
        "doc_log_hr_2026",
        "tenant_logistics_za",
        "HR Policy 6.1 (Depot Leave & Shift Swaps)",
        date(2026, 3, 1),
        None,
        (
            "Logistics depot drivers may swap rostered weekday shifts with supervisor approval "
            "at least 48 hours in advance. Annual leave accrues at 1.25 days per completed month."
        ),
    ),
    PolicyChunkSpec(
        "log_hr_2026_uniform",
        "doc_log_hr_2026",
        "tenant_logistics_za",
        "HR Policy 8.4 (Uniform & Safety Gear)",
        date(2026, 3, 1),
        None,
        (
            "Highveld Freight & Logistics issues one pair of steel-toe safety boots and two "
            "high-visibility vests per year to active warehouse and fleet staff."
        ),
    ),
    PolicyChunkSpec(
        "ret_hr_2026_bonus",
        "doc_ret_hr_2026",
        "tenant_retail_za",
        "Retail Policy 10.2 (Festive Incentive)",
        date(2026, 3, 1),
        None,
        (
            "Cape Metro Retail seasonal store incentive applies only to tenant_retail_za "
            "associates achieving December attendance targets."
        ),
    ),
)
