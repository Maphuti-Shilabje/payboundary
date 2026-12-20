# 05 — Statutory Domain Specification (SARS & BCEA)

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [01-product-requirements.md](01-product-requirements.md), [02-software-requirements-spec.md](02-software-requirements-spec.md)
Updated: 2026-12-20

This document specifies the exact South African payroll, tax, UIF, and labour-law rules implemented by the pure-Python engine (`engine/`). No LLM computes final monetary figures; the model only extracts inputs and explains outputs produced here.

## 1. SARS 2026/2027 individual income tax (1 March 2026 – 28 February 2027)

### 1.1 Tax brackets

| Taxable income band (ZAR/year) | Formula (ZAR/year) |
|---|---|
| 1 – 245,100 | 18% of taxable income |
| 245,101 – 383,100 | R44,118 + 26% of amount above R245,100 |
| 383,101 – 530,200 | R79,998 + 31% of amount above R383,100 |
| 530,201 – 695,800 | R125,599 + 36% of amount above R530,200 |
| 695,801 – 887,000 | R185,215 + 39% of amount above R695,800 |
| 887,001 – 1,878,600 | R259,783 + 41% of amount above R887,000 |
| 1,878,601 and above | R666,339 + 45% of amount above R1,878,600 |

### 1.2 Rebates and tax-free thresholds

| Category | Annual rebate | Tax-free threshold (annual) |
|---|---|---|
| Primary (all taxpayers) | R17,820 | R99,000 |
| Secondary (65 and older) | R9,765 | R153,250 |
| Tertiary (75 and older) | R3,249 | R171,300 |

Rebates stack cumulatively: a taxpayer aged 75+ receives Primary + Secondary + Tertiary (R30,834 total). Annual tax is floored at R0.00.

### 1.3 Retirement fund deduction cap

- Deductible limit: up to 27.5% of the greater of remuneration or taxable income.
- 2026/2027 annual cap: R430,000/year.
- Previous 2025/2026 annual cap: R350,000/year.

This change is intentionally seeded in the RAG corpus (superseded 2025 policy handbook vs active 2026/2027 guides) so temporal filtering tests catch stale deductions.

## 2. Unemployment Insurance Fund (UIF)

- Employee contribution: 1% of monthly remuneration.
- Employer contribution: 1% of monthly remuneration (tracked for reporting; employee payslip deduction is 1%).
- Monthly remuneration ceiling: R17,712.00 (R212,544.00/year).
- Maximum monthly employee contribution: R177.12.
- Maximum monthly employer contribution: R177.12 (combined R354.24/month).

If gross monthly remuneration is at or below R17,712.00, UIF is 1% of gross. Above R17,712.00, UIF is fixed at R177.12.

## 3. BCEA earnings threshold and working-time rules

### 3.1 Earnings threshold (effective 1 May 2026)

Per Government Notice No. 7384 in Government Gazette No. 54544 (published 17 April 2026):
- Active threshold (from 1 May 2026): R269,600.90/year (R22,466.74/month).
- Previous threshold (April 2025 – 30 April 2026): R261,748.45/year (approx. R21,812.37/month).

Employees earning at or below the threshold automatically receive statutory protections under BCEA sections 9 (ordinary hours), 10 (overtime), 11 (compressed work week), 12 (averaging), 14 (meal intervals), 15 (daily/weekly rest), 16 (Sunday work), 17 (night work), and 18 (public holidays). Employees above the threshold rely on their contract or collective agreement, not automatic statutory floors.

### 3.2 What counts toward the threshold (BCEA s6(3))

"Earnings" means regular gross remuneration before statutory deductions (PAYE, UIF, employee pension, medical aid). The engine must exclude:
- Overtime payments (the core BCEA threshold trap)
- Employer contributions (company-paid pension/medical)
- Transport and subsistence allowances
- Achievement awards and discretionary bonuses

### 3.3 Ordinary hours, overtime, Sunday, and public-holiday rates

- Section 9 (ordinary hours): standard maximum 45 hours/week (195 ordinary hours/month for full-time salaried conversion: 45 × 52 / 12 = 195). Hourly rate = `monthly_base_salary / ordinary_monthly_hours`.
- Section 10 (weekday and Saturday overtime): 1.5x ordinary hourly rate, capped at 10 hours/week. Hours exceeding 10h/week trigger a compliance flag (`OT_CAP_EXCEEDED`) for HR/manager review while still calculating owed remuneration for hours actually worked.
- Section 16 (Sunday work):
  - Unscheduled Sunday (employee does not ordinarily work Sundays): 2.0x ordinary hourly rate for time worked, with a minimum floor of one ordinary day's wage.
  - Rostered Sunday (employee ordinarily works Sundays): 1.5x ordinary hourly rate for time worked.
- Section 18 (public holidays):
  - Public holiday falling on a day the employee ordinarily works:
    - If worked: minimum double-day floor (at least twice ordinary daily wage, or ordinary daily wage plus actual time worked if higher).
    - If not worked: ordinary daily wage still owed.
  - Public holiday falling on a day the employee does not ordinarily work: if worked, ordinary daily wage plus amount earned for actual time worked.

Note: collective agreements or bargaining-council overrides are outside the engine's scope and trigger `ESCALATE_TO_HR` (BR-004).

## 4. Exact Python calculation rules

- Arithmetic type: `decimal.Decimal` only. Binary `float` is forbidden inside `engine/`.
- Intermediate precision: keep full `Decimal` precision through hourly rate, overtime lines, and annualization.
- Cent rounding: quantize final line items (`overtime_pay`, `sunday_holiday_pay`, `gross_pay`, `paye`, `uif`, `net_pay`, `adjustment_delta`) to `Decimal("0.01")` using `ROUND_HALF_UP`.
- Tolerance: test oracle compares to ±R0.01.
- Monthly PAYE method (standard non-bonus remuneration):
  1. `gross_monthly = round_cent(base_pay + overtime_pay + sunday_holiday_pay)`
  2. `taxable_monthly = max(Decimal("0.00"), gross_monthly - min(retirement_contrib_monthly, cap_monthly))` where `cap_monthly = min(gross_monthly * 0.275, annual_retirement_cap / 12)`.
  3. `annual_taxable = taxable_monthly * 12`
  4. Apply progressive bracket table for `tax_year`.
  5. Subtract applicable age rebates; floor at `Decimal("0.00")`.
  6. `paye_monthly = round_cent(annual_tax / 12)`.
- UIF method: `uif_monthly = round_cent(min(gross_monthly, uif_monthly_ceiling) * Decimal("0.01"))`.
- Net pay: `net_monthly = round_cent(gross_monthly - paye_monthly - uif_monthly - retirement_contrib_monthly)`.
- Adjustment delta: `adjustment_delta = round_cent(recalculated_net_monthly - recorded_net_monthly)` (also report gross delta so managers see both pre-tax and take-home impact).

## 5. Versioned parameter table schema

Statutory parameters live in `engine/params/` keyed by `tax_year` and `effective_from` / `effective_to` (never hardcoded inline in functions):

```python
TaxYearParams(
    tax_year="2026_2027",
    effective_from=date(2026, 3, 1),
    effective_to=date(2027, 2, 28),
    brackets=(...),            # tuple of (lower, upper, base_tax, rate)
    primary_rebate=Decimal("17820.00"),
    secondary_rebate=Decimal("9765.00"),
    tertiary_rebate=Decimal("3249.00"),
    retirement_deduction_pct=Decimal("0.275"),
    retirement_annual_cap=Decimal("430000.00"),
    uif_rate=Decimal("0.01"),
    uif_monthly_ceiling=Decimal("17712.00"),
    uif_monthly_max=Decimal("177.12"),
)

BceaThresholdParams(
    effective_from=date(2026, 5, 1),
    effective_to=None,
    gazette_ref="GN 7384 / GG 54544 (17 April 2026)",
    annual_threshold=Decimal("269600.90"),
    monthly_threshold=Decimal("22466.74"),
    ordinary_monthly_hours=Decimal("195"),
    weekday_ot_multiplier=Decimal("1.5"),
    weekly_ot_cap_hours=Decimal("10"),
    sunday_unscheduled_multiplier=Decimal("2.0"),
    sunday_rostered_multiplier=Decimal("1.5"),
)
```

For dates between 1 March 2026 and 30 April 2026, the engine selects the prior `BceaThresholdParams` row (R261,748.45/yr) while using `TaxYearParams("2026_2027")`.

## 6. Worked examples

### Example 1: Standard weekday overtime + unscheduled Sunday

Inputs: base R14,500.00/mo, 195 ordinary hours/mo, under age 65, no retirement deduction, 12h weekday OT (within weekly cap), 8h unscheduled Sunday, incident date 14 November 2026.

- Threshold check: base R14,500.00 <= R22,466.74 -> eligible (BCEA s6(3)).
- Hourly rate: `14500 / 195 = R74.358974...`
- Weekday OT: `74.358974 * 1.5 * 12 = R1,338.4615...`
- Unscheduled Sunday: `74.358974 * 2.0 * 8 = R1,189.7436...`
- Gross monthly: `round(14500 + 1338.4615 + 1189.7436) = R17,028.21`
- Annualized taxable: `17028.21 * 12 = R204,338.52` (Bracket 1: 18%)
- Annual tax: `204338.52 * 0.18 - 17820 = R18,960.9336`
- Monthly PAYE: `round(18960.9336 / 12) = R1,580.08`
- Monthly UIF: `round(17028.21 * 0.01) = R170.28` (below R17,712 ceiling)
- Net pay: `17028.21 - 1580.08 - 170.28 = R15,277.85`

### Example 2: BCEA s6(3) threshold trap + Bracket 2 crossing + UIF cap

Inputs: base R21,900.00/mo, 195 ordinary hours/mo, under age 65, no retirement deduction, 10h weekday OT @ 1.5x, 8h unscheduled Sunday @ 2.0x, incident date 14 November 2026.

- Threshold check: base R21,900.00 <= R22,466.74 -> eligible despite gross exceeding R22,466.74 (overtime excluded per s6(3)).
- Hourly rate: `21900 / 195 = R112.307692...`
- Weekday OT: `R1,684.62`
- Unscheduled Sunday: `R1,796.92`
- Total OT: `R3,481.54`
- Gross monthly: `R25,381.54` (above R22,466.74, trap for naive LLMs)
- Annualized taxable: `25381.54 * 12 = R304,578.48` (Bracket 2: R44,118 + 26% above R245,100)
- Annual tax: `44118 + (304578.48 - 245100) * 0.26 - 17820 = R41,762.4048`
- Monthly PAYE: `round(41762.4048 / 12) = R3,480.20`
- Monthly UIF: `R177.12` (capped at R17,712 ceiling)
- Net pay: `25381.54 - 3480.20 - 177.12 = R21,724.22`

### Example 3: Above-threshold salaried worker and escalation

Inputs: base R24,000.00/mo (no OT), claiming 6h unscheduled Sunday @ 2.0x, no contractual Sunday clause on file.

- Threshold check: base R24,000.00 > R22,466.74 -> excluded from automatic BCEA s16 protection.
- Action: engine returns `eligible=False`, `rule_id=BCEA_S6_3_ABOVE_THRESHOLD`, `adjustment_delta=R0.00`, and notes that contractual terms govern. If a contract clause is disputed or ambiguous, escalate to HR/manager.

## 7. Statutory golden-case coverage (25 cases)

The 25 statutory cases in `evals/golden_v1.jsonl` cover:
- Below-threshold OT + unscheduled Sunday (standard) — 4 cases
- BCEA s6(3) trap (base below R22,466.74, gross above) — 5 cases
- Rostered Sunday (1.5x) vs unscheduled Sunday (2.0x) and minimum day-wage floor — 4 cases
- Public holiday double-day floor (ordinarily worked vs not ordinarily worked) — 3 cases
- SARS bracket boundary crossings (R245,100, R383,100, and primary/secondary/tertiary rebates) — 4 cases
- UIF ceiling exact boundary (R17,711 vs R17,712 vs R17,713) — 2 cases
- Pre-1 May 2026 vs post-1 May 2026 threshold date switch — 2 cases
- Retirement deduction cap (R350,000 vs R430,000) — 1 case

## 8. Primary references

- SARS 2026/2027 Tax Rates for Individuals & Employer's Guide (PAYE)
- SARS UIF Contribution Guide (monthly ceiling R17,712, max R177.12)
- Basic Conditions of Employment Act 75 of 1997 (Sections 6(3), 9, 10, 16, 18)
- Government Notice No. 7384, Government Gazette No. 54544 (17 April 2026, effective 1 May 2026)
