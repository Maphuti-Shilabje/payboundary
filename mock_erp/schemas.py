from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

MONEY_PATTERN = r"^-?[0-9]+\.[0-9]{2}$"


def fmt_money(value: Decimal | str | int | float) -> str:
    return f"{Decimal(str(value)).quantize(Decimal('0.01'))}"


class PayslipResponse(BaseModel):
    payslip_id: str
    tenant_id: str
    employee_id: str
    pay_period: str
    age_band: str
    monthly_base_salary: str
    ordinary_monthly_hours: str
    ordinarily_works_sunday: bool
    retirement_contrib_monthly: str
    base_pay: str
    overtime_pay: str
    sunday_holiday_pay: str
    gross_pay: str
    paye: str
    uif: str
    net_pay: str
    record_version: int


class ShiftRecordResponse(BaseModel):
    shift_id: str
    tenant_id: str
    employee_id: str
    shift_date: date
    day_type: str
    hours_worked: str
    is_overtime: bool


class ShiftListResponse(BaseModel):
    tenant_id: str
    employee_id: str
    shifts: list[ShiftRecordResponse]


class AdjustmentCreateRequest(BaseModel):
    adjustment_id: str = Field(min_length=3, max_length=128)
    employee_id: str = Field(min_length=3, max_length=64)
    payslip_id: str = Field(min_length=3, max_length=128)
    run_id: str = Field(min_length=8, max_length=64)
    gross_delta: str = Field(pattern=MONEY_PATTERN)
    paye_delta: str = Field(pattern=MONEY_PATTERN)
    uif_delta: str = Field(pattern=MONEY_PATTERN)
    net_delta: str = Field(pattern=MONEY_PATTERN)
    overtime_delta: str = Field(default="0.00", pattern=MONEY_PATTERN)
    sunday_holiday_delta: str = Field(default="0.00", pattern=MONEY_PATTERN)
    rule_ids: list[str] = Field(default_factory=list)
    approved_by: str | None = None


class AdjustmentResponse(BaseModel):
    adjustment_id: str
    tenant_id: str
    employee_id: str
    payslip_id: str
    idempotency_key: str
    run_id: str
    gross_delta: str
    paye_delta: str
    uif_delta: str
    net_delta: str
    rule_ids: list[str]
    approved_by: str | None = None
    record_version: int
    replayed: bool = False


class MutatePayslipRequest(BaseModel):
    base_pay: str | None = Field(default=None, pattern=MONEY_PATTERN)
    overtime_pay: str | None = Field(default=None, pattern=MONEY_PATTERN)
    sunday_holiday_pay: str | None = Field(default=None, pattern=MONEY_PATTERN)
    gross_pay: str | None = Field(default=None, pattern=MONEY_PATTERN)
    paye: str | None = Field(default=None, pattern=MONEY_PATTERN)
    uif: str | None = Field(default=None, pattern=MONEY_PATTERN)
    net_pay: str | None = Field(default=None, pattern=MONEY_PATTERN)
