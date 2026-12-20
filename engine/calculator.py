from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from engine.models import AgeBand, PayrollDiff, PayrollInput, PayslipSnapshot
from engine.params import AUTO_APPROVE_MAX_ZAR, get_bcea_params, get_tax_year_params

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
TWELVE = Decimal("12")


def round_cent(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def evaluate_bcea_eligibility(
    monthly_base_salary: Decimal, incident_date: date
) -> tuple[bool, list[str]]:
    params = get_bcea_params(incident_date)
    if monthly_base_salary <= params.monthly_threshold:
        return True, ["BCEA_S6_3_ELIGIBLE"]
    return False, ["BCEA_S6_3_ABOVE_THRESHOLD"]


def calculate_overtime_and_premiums(
    *,
    monthly_base_salary: Decimal,
    ordinary_monthly_hours: Decimal,
    weekday_ot_hours: Decimal,
    max_weekly_ot_hours: Decimal,
    unscheduled_sunday_hours: Decimal,
    rostered_sunday_hours: Decimal,
    public_holiday_hours: Decimal,
    public_holiday_ordinarily_worked: bool,
    incident_date: date,
) -> tuple[Decimal, Decimal, list[str], list[str]]:
    params = get_bcea_params(incident_date)
    hourly_rate = monthly_base_salary / ordinary_monthly_hours
    ordinary_daily_wage = hourly_rate * params.ordinary_daily_hours

    rule_ids: list[str] = []
    flags: list[str] = []

    overtime_pay = Decimal("0")
    if weekday_ot_hours > 0:
        overtime_pay = hourly_rate * params.weekday_ot_multiplier * weekday_ot_hours
        rule_ids.append("BCEA_S10_OT_1_5X")
        if max_weekly_ot_hours > params.weekly_ot_cap_hours:
            flags.append("OT_CAP_EXCEEDED")

    sunday_holiday_pay = Decimal("0")
    if unscheduled_sunday_hours > 0:
        raw_sunday = hourly_rate * params.sunday_unscheduled_multiplier * unscheduled_sunday_hours
        sunday_holiday_pay += max(raw_sunday, ordinary_daily_wage)
        rule_ids.append("BCEA_S16_SUNDAY_UNSCHEDULED_2X")

    if rostered_sunday_hours > 0:
        sunday_holiday_pay += (
            hourly_rate * params.sunday_rostered_multiplier * rostered_sunday_hours
        )
        rule_ids.append("BCEA_S16_SUNDAY_ROSTERED_1_5X")

    if public_holiday_hours > 0:
        actual_time_pay = hourly_rate * public_holiday_hours
        if public_holiday_ordinarily_worked:
            # Base salary already pays 1 ordinary day; extra owed tops up to double-day floor.
            sunday_holiday_pay += max(ordinary_daily_wage, actual_time_pay)
            rule_ids.append("BCEA_S18_PUBLIC_HOLIDAY_DOUBLE_DAY")
        else:
            sunday_holiday_pay += ordinary_daily_wage + actual_time_pay
            rule_ids.append("BCEA_S18_PUBLIC_HOLIDAY_UNSCHEDULED")

    return overtime_pay, sunday_holiday_pay, rule_ids, flags


def calculate_paye_uif(
    *,
    gross_monthly: Decimal,
    incident_date: date,
    age_band: AgeBand,
    retirement_contrib_monthly: Decimal = Decimal("0"),
) -> tuple[Decimal, Decimal]:
    params = get_tax_year_params(incident_date)

    # Monthly retirement deduction cap: 27.5% of gross or annual_cap / 12, whichever is lower.
    pct_cap = gross_monthly * params.retirement_deduction_pct
    annual_cap_monthly = params.retirement_annual_cap / TWELVE
    deductible_retirement = min(retirement_contrib_monthly, pct_cap, annual_cap_monthly)

    taxable_monthly = max(ZERO, gross_monthly - deductible_retirement)
    annual_taxable = taxable_monthly * TWELVE

    annual_tax = ZERO
    for bracket in params.brackets:
        if bracket.upper is None or annual_taxable <= bracket.upper:
            annual_tax = bracket.base_tax + (annual_taxable - bracket.lower) * bracket.rate
            break

    rebate = params.primary_rebate
    if age_band in (AgeBand.AGE_65_TO_74, AgeBand.AGE_75_PLUS):
        rebate += params.secondary_rebate
    if age_band == AgeBand.AGE_75_PLUS:
        rebate += params.tertiary_rebate

    annual_tax = max(ZERO, annual_tax - rebate)
    paye_monthly = round_cent(annual_tax / TWELVE)

    uif_base = min(gross_monthly, params.uif_monthly_ceiling)
    uif_monthly = min(round_cent(uif_base * params.uif_rate), params.uif_monthly_max)
    return paye_monthly, uif_monthly


def compute_payroll_diff(
    inp: PayrollInput,
    recorded: PayslipSnapshot | None = None,
) -> PayrollDiff:
    tax_params = get_tax_year_params(inp.incident_date)
    bcea_eligible, eligibility_rules = evaluate_bcea_eligibility(
        inp.monthly_base_salary, inp.incident_date
    )

    rule_ids = list(eligibility_rules)
    flags: list[str] = []

    if bcea_eligible:
        ot_raw, sun_hol_raw, premium_rules, flags = calculate_overtime_and_premiums(
            monthly_base_salary=inp.monthly_base_salary,
            ordinary_monthly_hours=inp.ordinary_monthly_hours,
            weekday_ot_hours=inp.weekday_ot_hours,
            max_weekly_ot_hours=inp.max_weekly_ot_hours,
            unscheduled_sunday_hours=inp.unscheduled_sunday_hours,
            rostered_sunday_hours=inp.rostered_sunday_hours,
            public_holiday_hours=inp.public_holiday_hours,
            public_holiday_ordinarily_worked=inp.public_holiday_ordinarily_worked,
            incident_date=inp.incident_date,
        )
        rule_ids.extend(premium_rules)
    else:
        ot_raw = Decimal("0")
        sun_hol_raw = Decimal("0")

    base_pay = round_cent(inp.monthly_base_salary)
    overtime_pay = round_cent(ot_raw)
    sunday_holiday_pay = round_cent(sun_hol_raw)
    gross_pay = round_cent(inp.monthly_base_salary + ot_raw + sun_hol_raw)

    paye, uif = calculate_paye_uif(
        gross_monthly=gross_pay,
        incident_date=inp.incident_date,
        age_band=inp.age_band,
        retirement_contrib_monthly=inp.retirement_contrib_monthly,
    )
    net_pay = round_cent(gross_pay - paye - uif - inp.retirement_contrib_monthly)

    if recorded is None:
        gross_delta = ZERO
        paye_delta = ZERO
        uif_delta = ZERO
        adjustment_delta = ZERO
    else:
        gross_delta = round_cent(gross_pay - recorded.gross_pay)
        paye_delta = round_cent(paye - recorded.paye)
        uif_delta = round_cent(uif - recorded.uif)
        adjustment_delta = round_cent(net_pay - recorded.net_pay)

    requires_hitl = abs(adjustment_delta) > AUTO_APPROVE_MAX_ZAR or "OT_CAP_EXCEEDED" in flags

    return PayrollDiff(
        tax_year=tax_params.tax_year,
        bcea_eligible=bcea_eligible,
        base_pay=base_pay,
        overtime_pay=overtime_pay,
        sunday_holiday_pay=sunday_holiday_pay,
        gross_pay=gross_pay,
        paye=paye,
        uif=uif,
        net_pay=net_pay,
        gross_delta=gross_delta,
        paye_delta=paye_delta,
        uif_delta=uif_delta,
        adjustment_delta=adjustment_delta,
        requires_hitl=requires_hitl,
        rule_ids=tuple(rule_ids),
        compliance_flags=tuple(flags),
    )
