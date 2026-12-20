from datetime import date
from decimal import Decimal

import pytest

from engine import (
    AgeBand,
    PayrollInput,
    PayslipSnapshot,
    calculate_overtime_and_premiums,
    calculate_paye_uif,
    compute_payroll_diff,
    evaluate_bcea_eligibility,
)
from engine.params import get_bcea_params, get_tax_year_params


def test_worked_example_1_standard_ot_and_unscheduled_sunday() -> None:
    inp = PayrollInput(
        employee_id="EMP-1001",
        incident_date=date(2026, 11, 14),
        monthly_base_salary=Decimal("14500.00"),
        ordinary_monthly_hours=Decimal("195"),
        age_band=AgeBand.UNDER_65,
        weekday_ot_hours=Decimal("12"),
        max_weekly_ot_hours=Decimal("6"),
        unscheduled_sunday_hours=Decimal("8"),
    )
    res = compute_payroll_diff(inp)
    assert res.bcea_eligible is True
    assert res.gross_pay == Decimal("17028.21")
    assert res.paye == Decimal("1580.08")
    assert res.uif == Decimal("170.28")
    assert res.net_pay == Decimal("15277.85")
    assert "OT_CAP_EXCEEDED" not in res.compliance_flags


def test_worked_example_2_bcea_s6_3_threshold_trap_and_bracket_2() -> None:
    inp = PayrollInput(
        employee_id="EMP-1002",
        incident_date=date(2026, 11, 14),
        monthly_base_salary=Decimal("21900.00"),
        ordinary_monthly_hours=Decimal("195"),
        age_band=AgeBand.UNDER_65,
        weekday_ot_hours=Decimal("10"),
        max_weekly_ot_hours=Decimal("5"),
        unscheduled_sunday_hours=Decimal("8"),
    )
    res = compute_payroll_diff(inp)
    assert res.bcea_eligible is True
    assert res.overtime_pay == Decimal("1684.62")
    assert res.sunday_holiday_pay == Decimal("1796.92")
    assert res.gross_pay == Decimal("25381.54")
    assert res.paye == Decimal("3480.20")
    assert res.uif == Decimal("177.12")
    assert res.net_pay == Decimal("21724.22")


def test_worked_example_3_above_threshold_excluded() -> None:
    recorded = PayslipSnapshot(
        base_pay=Decimal("24000.00"),
        overtime_pay=Decimal("0.00"),
        sunday_holiday_pay=Decimal("0.00"),
        gross_pay=Decimal("24000.00"),
        paye=Decimal("3121.00"),
        uif=Decimal("177.12"),
        net_pay=Decimal("20701.88"),
    )
    inp = PayrollInput(
        employee_id="EMP-2001",
        incident_date=date(2026, 11, 14),
        monthly_base_salary=Decimal("24000.00"),
        ordinary_monthly_hours=Decimal("195"),
        age_band=AgeBand.UNDER_65,
        unscheduled_sunday_hours=Decimal("6"),
    )
    res = compute_payroll_diff(inp, recorded=recorded)
    assert res.bcea_eligible is False
    assert "BCEA_S6_3_ABOVE_THRESHOLD" in res.rule_ids
    assert res.overtime_pay == Decimal("0.00")
    assert res.sunday_holiday_pay == Decimal("0.00")
    assert res.adjustment_delta == Decimal("0.00")


def test_bcea_threshold_date_switch_may_2026() -> None:
    # R22,000 base: above pre-May 2026 threshold (R21,812.37), below May 2026 (R22,466.74)
    eligible_apr, rules_apr = evaluate_bcea_eligibility(
        Decimal("22000.00"), date(2026, 4, 30)
    )
    eligible_may, rules_may = evaluate_bcea_eligibility(
        Decimal("22000.00"), date(2026, 5, 1)
    )
    assert eligible_apr is False
    assert "BCEA_S6_3_ABOVE_THRESHOLD" in rules_apr
    assert eligible_may is True
    assert "BCEA_S6_3_ELIGIBLE" in rules_may


@pytest.mark.parametrize(
    ("gross", "expected_uif"),
    [
        (Decimal("17711.00"), Decimal("177.11")),
        (Decimal("17712.00"), Decimal("177.12")),
        (Decimal("17713.00"), Decimal("177.12")),
        (Decimal("50000.00"), Decimal("177.12")),
    ],
)
def test_uif_monthly_ceiling_boundaries(gross: Decimal, expected_uif: Decimal) -> None:
    _, uif = calculate_paye_uif(
        gross_monthly=gross,
        incident_date=date(2026, 11, 14),
        age_band=AgeBand.UNDER_65,
    )
    assert uif == expected_uif


@pytest.mark.parametrize(
    ("annual_income", "age_band", "expected_monthly_paye"),
    [
        (Decimal("99000.00"), AgeBand.UNDER_65, Decimal("0.00")),
        (Decimal("245100.00"), AgeBand.UNDER_65, Decimal("2191.50")),
        (Decimal("383100.00"), AgeBand.UNDER_65, Decimal("5181.50")),
        (Decimal("530200.00"), AgeBand.UNDER_65, Decimal("8981.58")),
        (Decimal("695800.00"), AgeBand.UNDER_65, Decimal("13949.58")),
        (Decimal("887000.00"), AgeBand.UNDER_65, Decimal("20163.58")),
        (Decimal("1878600.00"), AgeBand.UNDER_65, Decimal("54043.25")),
        (Decimal("2000000.00"), AgeBand.UNDER_65, Decimal("58595.75")),
        (Decimal("153250.00"), AgeBand.AGE_65_TO_74, Decimal("0.00")),
        (Decimal("171300.00"), AgeBand.AGE_75_PLUS, Decimal("0.00")),
    ],
)
def test_sars_2026_2027_brackets_and_age_rebates(
    annual_income: Decimal, age_band: AgeBand, expected_monthly_paye: Decimal
) -> None:
    gross_monthly = annual_income / Decimal("12")
    paye, _ = calculate_paye_uif(
        gross_monthly=gross_monthly,
        incident_date=date(2026, 11, 14),
        age_band=age_band,
    )
    assert paye == expected_monthly_paye


def test_retirement_deduction_cap_2025_vs_2026() -> None:
    p_2025 = get_tax_year_params(date(2026, 2, 1))
    p_2026 = get_tax_year_params(date(2026, 3, 1))
    assert p_2025.retirement_annual_cap == Decimal("350000.00")
    assert p_2026.retirement_annual_cap == Decimal("430000.00")

    # High earner contributing R36,000/mo (R432k/yr) on R200,000/mo gross
    paye_2025, _ = calculate_paye_uif(
        gross_monthly=Decimal("200000.00"),
        incident_date=date(2026, 2, 1),
        age_band=AgeBand.UNDER_65,
        retirement_contrib_monthly=Decimal("36000.00"),
    )
    paye_2026, _ = calculate_paye_uif(
        gross_monthly=Decimal("200000.00"),
        incident_date=date(2026, 3, 1),
        age_band=AgeBand.UNDER_65,
        retirement_contrib_monthly=Decimal("36000.00"),
    )
    assert paye_2026 < paye_2025


def test_rostered_vs_unscheduled_sunday_and_daily_wage_floor() -> None:
    # 2h unscheduled Sunday still owes at least 1 ordinary day's wage (195h / 26 ≈ 7.5h or 9h)
    ot, sun_unsched, _, flags = calculate_overtime_and_premiums(
        monthly_base_salary=Decimal("19500.00"),
        ordinary_monthly_hours=Decimal("195"),
        weekday_ot_hours=Decimal("0"),
        max_weekly_ot_hours=Decimal("0"),
        unscheduled_sunday_hours=Decimal("2"),
        rostered_sunday_hours=Decimal("0"),
        public_holiday_hours=Decimal("0"),
        public_holiday_ordinarily_worked=True,
        incident_date=date(2026, 11, 14),
    )
    # Hourly = 100, ordinary day = 9h -> floor = R900.00 (vs 2h * 2.0 * 100 = R400)
    assert ot == Decimal("0.00")
    assert sun_unsched == Decimal("900.00")
    assert flags == []

    # 8h rostered Sunday @ 1.5x = 8 * 1.5 * 100 = R1,200.00
    _, sun_roster, _, _ = calculate_overtime_and_premiums(
        monthly_base_salary=Decimal("19500.00"),
        ordinary_monthly_hours=Decimal("195"),
        weekday_ot_hours=Decimal("0"),
        max_weekly_ot_hours=Decimal("0"),
        unscheduled_sunday_hours=Decimal("0"),
        rostered_sunday_hours=Decimal("8"),
        public_holiday_hours=Decimal("0"),
        public_holiday_ordinarily_worked=True,
        incident_date=date(2026, 11, 14),
    )
    assert sun_roster == Decimal("1200.00")


def test_public_holiday_double_day_floor() -> None:
    # Hourly = 100, daily = 9h (R900). Worked 4h on ordinarily-worked public holiday -> double day (R1,800)
    # Base pay already covers 1 ordinary day (R900), so extra premium owed is max(R900, 4h*100) = R900.00
    _, ph_extra, _, _ = calculate_overtime_and_premiums(
        monthly_base_salary=Decimal("19500.00"),
        ordinary_monthly_hours=Decimal("195"),
        weekday_ot_hours=Decimal("0"),
        max_weekly_ot_hours=Decimal("0"),
        unscheduled_sunday_hours=Decimal("0"),
        rostered_sunday_hours=Decimal("0"),
        public_holiday_hours=Decimal("4"),
        public_holiday_ordinarily_worked=True,
        incident_date=date(2026, 11, 14),
    )
    assert ph_extra == Decimal("900.00")

    # Not ordinarily worked: ordinary daily wage (R900) + actual time worked (4h * 100 = R400) = R1,300
    _, ph_unsched, _, _ = calculate_overtime_and_premiums(
        monthly_base_salary=Decimal("19500.00"),
        ordinary_monthly_hours=Decimal("195"),
        weekday_ot_hours=Decimal("0"),
        max_weekly_ot_hours=Decimal("0"),
        unscheduled_sunday_hours=Decimal("0"),
        rostered_sunday_hours=Decimal("0"),
        public_holiday_hours=Decimal("4"),
        public_holiday_ordinarily_worked=False,
        incident_date=date(2026, 11, 14),
    )
    assert ph_unsched == Decimal("1300.00")


def test_weekly_ot_cap_sets_compliance_flag() -> None:
    inp = PayrollInput(
        employee_id="EMP-1009",
        incident_date=date(2026, 11, 14),
        monthly_base_salary=Decimal("14500.00"),
        ordinary_monthly_hours=Decimal("195"),
        age_band=AgeBand.UNDER_65,
        weekday_ot_hours=Decimal("14"),
        max_weekly_ot_hours=Decimal("12"),
    )
    res = compute_payroll_diff(inp)
    assert "OT_CAP_EXCEEDED" in res.compliance_flags
    assert res.overtime_pay > Decimal("0.00")


def test_line_item_diff_against_recorded_payslip() -> None:
    recorded = PayslipSnapshot(
        base_pay=Decimal("14500.00"),
        overtime_pay=Decimal("0.00"),
        sunday_holiday_pay=Decimal("0.00"),
        gross_pay=Decimal("14500.00"),
        paye=Decimal("1125.00"),
        uif=Decimal("145.00"),
        net_pay=Decimal("13230.00"),
    )
    inp = PayrollInput(
        employee_id="EMP-1001",
        incident_date=date(2026, 11, 14),
        monthly_base_salary=Decimal("14500.00"),
        ordinary_monthly_hours=Decimal("195"),
        age_band=AgeBand.UNDER_65,
        weekday_ot_hours=Decimal("12"),
        max_weekly_ot_hours=Decimal("6"),
        unscheduled_sunday_hours=Decimal("8"),
    )
    res = compute_payroll_diff(inp, recorded=recorded)
    assert res.gross_delta == Decimal("2528.21")
    assert res.paye_delta == Decimal("455.08")
    assert res.uif_delta == Decimal("25.28")
    assert res.adjustment_delta == Decimal("2047.85")
    assert res.requires_hitl is False


def test_bcea_gazette_ref_is_set() -> None:
    params = get_bcea_params(date(2026, 5, 1))
    assert params.annual_threshold == Decimal("269600.90")
    assert params.monthly_threshold == Decimal("22466.74")
    assert "GN 7384" in params.gazette_ref
