from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum


class AgeBand(StrEnum):
    UNDER_65 = "under_65"
    AGE_65_TO_74 = "65_to_74"
    AGE_75_PLUS = "75_plus"


@dataclass(frozen=True)
class PayrollInput:
    employee_id: str
    incident_date: date
    monthly_base_salary: Decimal
    ordinary_monthly_hours: Decimal = Decimal("195")
    age_band: AgeBand = AgeBand.UNDER_65
    weekday_ot_hours: Decimal = Decimal("0")
    max_weekly_ot_hours: Decimal = Decimal("0")
    unscheduled_sunday_hours: Decimal = Decimal("0")
    rostered_sunday_hours: Decimal = Decimal("0")
    public_holiday_hours: Decimal = Decimal("0")
    public_holiday_ordinarily_worked: bool = True
    retirement_contrib_monthly: Decimal = Decimal("0")


@dataclass(frozen=True)
class PayslipSnapshot:
    base_pay: Decimal
    overtime_pay: Decimal
    sunday_holiday_pay: Decimal
    gross_pay: Decimal
    paye: Decimal
    uif: Decimal
    net_pay: Decimal


@dataclass(frozen=True)
class PayrollDiff:
    tax_year: str
    bcea_eligible: bool
    base_pay: Decimal
    overtime_pay: Decimal
    sunday_holiday_pay: Decimal
    gross_pay: Decimal
    paye: Decimal
    uif: Decimal
    net_pay: Decimal
    gross_delta: Decimal
    paye_delta: Decimal
    uif_delta: Decimal
    adjustment_delta: Decimal
    requires_hitl: bool
    rule_ids: tuple[str, ...] = field(default_factory=tuple)
    compliance_flags: tuple[str, ...] = field(default_factory=tuple)
