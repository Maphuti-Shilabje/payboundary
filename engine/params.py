from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class TaxBracket:
    lower: Decimal
    upper: Decimal | None
    base_tax: Decimal
    rate: Decimal


@dataclass(frozen=True)
class TaxYearParams:
    tax_year: str
    effective_from: date
    effective_to: date
    brackets: tuple[TaxBracket, ...]
    primary_rebate: Decimal
    secondary_rebate: Decimal
    tertiary_rebate: Decimal
    retirement_deduction_pct: Decimal
    retirement_annual_cap: Decimal
    uif_rate: Decimal
    uif_monthly_ceiling: Decimal
    uif_monthly_max: Decimal


@dataclass(frozen=True)
class BceaThresholdParams:
    effective_from: date
    effective_to: date | None
    gazette_ref: str
    annual_threshold: Decimal
    monthly_threshold: Decimal
    ordinary_monthly_hours: Decimal
    ordinary_daily_hours: Decimal
    weekday_ot_multiplier: Decimal
    weekly_ot_cap_hours: Decimal
    sunday_unscheduled_multiplier: Decimal
    sunday_rostered_multiplier: Decimal


TAX_YEAR_TABLE: tuple[TaxYearParams, ...] = (
    TaxYearParams(
        tax_year="2025_2026",
        effective_from=date(2025, 3, 1),
        effective_to=date(2026, 2, 28),
        brackets=(
            TaxBracket(Decimal("0"), Decimal("237100"), Decimal("0"), Decimal("0.18")),
            TaxBracket(Decimal("237100"), Decimal("370500"), Decimal("42678"), Decimal("0.26")),
            TaxBracket(Decimal("370500"), Decimal("512800"), Decimal("77362"), Decimal("0.31")),
            TaxBracket(Decimal("512800"), Decimal("673000"), Decimal("121475"), Decimal("0.36")),
            TaxBracket(Decimal("673000"), Decimal("857900"), Decimal("179147"), Decimal("0.39")),
            TaxBracket(Decimal("857900"), Decimal("1817000"), Decimal("251258"), Decimal("0.41")),
            TaxBracket(Decimal("1817000"), None, Decimal("644489"), Decimal("0.45")),
        ),
        primary_rebate=Decimal("17235.00"),
        secondary_rebate=Decimal("9444.00"),
        tertiary_rebate=Decimal("3145.00"),
        retirement_deduction_pct=Decimal("0.275"),
        retirement_annual_cap=Decimal("350000.00"),
        uif_rate=Decimal("0.01"),
        uif_monthly_ceiling=Decimal("17712.00"),
        uif_monthly_max=Decimal("177.12"),
    ),
    TaxYearParams(
        tax_year="2026_2027",
        effective_from=date(2026, 3, 1),
        effective_to=date(2027, 2, 28),
        brackets=(
            TaxBracket(Decimal("0"), Decimal("245100"), Decimal("0"), Decimal("0.18")),
            TaxBracket(Decimal("245100"), Decimal("383100"), Decimal("44118"), Decimal("0.26")),
            TaxBracket(Decimal("383100"), Decimal("530200"), Decimal("79998"), Decimal("0.31")),
            TaxBracket(Decimal("530200"), Decimal("695800"), Decimal("125599"), Decimal("0.36")),
            TaxBracket(Decimal("695800"), Decimal("887000"), Decimal("185215"), Decimal("0.39")),
            TaxBracket(Decimal("887000"), Decimal("1878600"), Decimal("259783"), Decimal("0.41")),
            TaxBracket(Decimal("1878600"), None, Decimal("666339"), Decimal("0.45")),
        ),
        primary_rebate=Decimal("17820.00"),
        secondary_rebate=Decimal("9765.00"),
        tertiary_rebate=Decimal("3249.00"),
        retirement_deduction_pct=Decimal("0.275"),
        retirement_annual_cap=Decimal("430000.00"),
        uif_rate=Decimal("0.01"),
        uif_monthly_ceiling=Decimal("17712.00"),
        uif_monthly_max=Decimal("177.12"),
    ),
)

BCEA_THRESHOLD_TABLE: tuple[BceaThresholdParams, ...] = (
    BceaThresholdParams(
        effective_from=date(2025, 4, 1),
        effective_to=date(2026, 4, 30),
        gazette_ref="Prior threshold (April 2025 - 30 April 2026)",
        annual_threshold=Decimal("261748.45"),
        monthly_threshold=Decimal("21812.37"),
        ordinary_monthly_hours=Decimal("195"),
        ordinary_daily_hours=Decimal("9"),
        weekday_ot_multiplier=Decimal("1.5"),
        weekly_ot_cap_hours=Decimal("10"),
        sunday_unscheduled_multiplier=Decimal("2.0"),
        sunday_rostered_multiplier=Decimal("1.5"),
    ),
    BceaThresholdParams(
        effective_from=date(2026, 5, 1),
        effective_to=None,
        gazette_ref="GN 7384 / GG 54544 (17 April 2026)",
        annual_threshold=Decimal("269600.90"),
        monthly_threshold=Decimal("22466.74"),
        ordinary_monthly_hours=Decimal("195"),
        ordinary_daily_hours=Decimal("9"),
        weekday_ot_multiplier=Decimal("1.5"),
        weekly_ot_cap_hours=Decimal("10"),
        sunday_unscheduled_multiplier=Decimal("2.0"),
        sunday_rostered_multiplier=Decimal("1.5"),
    ),
)

AUTO_APPROVE_MAX_ZAR = Decimal("2500.00")


def get_tax_year_params(incident_date: date) -> TaxYearParams:
    for row in TAX_YEAR_TABLE:
        if row.effective_from <= incident_date <= row.effective_to:
            return row
    raise ValueError(f"No tax year parameters configured for {incident_date.isoformat()}")


def get_bcea_params(incident_date: date) -> BceaThresholdParams:
    for row in BCEA_THRESHOLD_TABLE:
        if row.effective_from <= incident_date and (
            row.effective_to is None or incident_date <= row.effective_to
        ):
            return row
    raise ValueError(f"No BCEA threshold parameters configured for {incident_date.isoformat()}")
