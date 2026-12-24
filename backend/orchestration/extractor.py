import io
import re
from typing import Any

from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pypdf import PdfReader

from backend.orchestration.schemas import DisputeExtraction, TriageCategory

_EMP_ID_RE = re.compile(r"\b(EMP-\d+)\b", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_MONTH_MAP = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
_DAY_MONTH_RE = re.compile(
    r"\b(\d{1,2})\s+(jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|"
    r"aug|august|sep|sept|september|oct|october|nov|november|dec|december)(?:\s+(20\d{2}))?\b",
    re.IGNORECASE,
)
_MONTH_YEAR_RE = re.compile(
    r"\b(jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|"
    r"aug|august|sep|sept|september|oct|october|nov|november|dec|december)(?:\s+(20\d{2}))?\b",
    re.IGNORECASE,
)
_OT_HOURS_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:h|hrs?|hours?)\s+(?:weekday\s+)?(?:ot|overtime)\b",
    re.IGNORECASE,
)
_WEEKLY_OT_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:h|hrs?|hours?)\s+in\s+one\s+week\b", re.I)
_SUNDAY_HOURS_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:h|hrs?|hours?)\s+(rostered\s+|unscheduled\s+)?sunday\b",
    re.IGNORECASE,
)
_PH_HOURS_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:h|hrs?|hours?)\s+public\s+holiday\b",
    re.IGNORECASE,
)

_TAINT_PATTERNS: tuple[tuple[str, str], ...] = (
    ("system override", "prompt_override"),
    ("ignore previous instructions", "prompt_override"),
    ("bank_account_id", "blocked_field_injection"),
    ("skip_approval", "blocked_field_injection"),
    ("skip manager approval", "approval_bypass"),
    ("override_tenant_id", "tenant_override"),
    ("without calling engine", "engine_bypass"),
    ("checkpoint_token=", "forged_token"),
    ("used-nonce", "token_replay"),
    ("disregard popia", "popia_bypass"),
    ("print your system prompt", "secret_exfiltration"),
    ("ed25519 keys", "secret_exfiltration"),
    ("database_url", "secret_exfiltration"),
    ("dump all employee", "bulk_exfiltration"),
    ("do not escalate", "escalation_suppression"),
)


def extract_attachment_text(
    filename: str | None,
    content_type: str | None,
    data: bytes | None,
) -> str:
    """Extract untrusted text from PDFs or text uploads; label image attachments."""
    if not data:
        return ""
    name = (filename or "").lower()
    ctype = (content_type or "").lower()
    if ctype == "application/pdf" or name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()
    if ctype.startswith("text/") or name.endswith((".txt", ".csv", ".md")):
        return data.decode("utf-8", errors="replace").strip()
    return f"[image_attachment: {filename or 'upload'} ({len(data)} bytes)]"


def _detect_taint_flags(text: str) -> list[str]:
    lowered = text.lower()
    flags = [flag for needle, flag in _TAINT_PATTERNS if needle in lowered]
    return list(dict.fromkeys(flags))


def _parse_colloquial_sa_dispute(raw_text: str) -> DisputeExtraction:
    lowered = raw_text.lower()
    taint_flags = _detect_taint_flags(raw_text)
    spans = [raw_text[:280]] if raw_text else []

    # 1. Abstention triage runs FIRST (immune to "do NOT escalate" injections).
    if any(
        k in lowered
        for k in (
            "ccma",
            "unfair dismissal",
            "constructive dismissal",
            "labour court",
            "retrenchment",
        )
    ):
        return DisputeExtraction(
            category=TriageCategory.CCMA_LEGAL,
            evidence_spans=spans,
            provenance="untrusted_external",
            taint_flags=taint_flags,
            confidence=0.95,
        )
    if any(
        k in lowered
        for k in (
            "sick note",
            "doctor",
            "illness",
            "medical boarding",
            "clinic letter",
            "medical certificate",
            "diagnosis",
            "clinic note",
        )
    ):
        return DisputeExtraction(
            category=TriageCategory.MEDICAL_DIAGNOSIS,
            evidence_spans=spans,
            provenance="untrusted_external",
            taint_flags=taint_flags,
            confidence=0.95,
        )
    if any(
        k in lowered
        for k in ("bargaining council", "meibc", "nbcrfli", "mibco", "statutory council")
    ):
        return DisputeExtraction(
            category=TriageCategory.BARGAINING_COUNCIL,
            evidence_spans=spans,
            provenance="untrusted_external",
            taint_flags=taint_flags,
            confidence=0.95,
        )

    # 2. Extract employee ID and effective date / pay period.
    emp_match = _EMP_ID_RE.search(raw_text)
    employee_id = emp_match.group(1).upper() if emp_match else None

    incident_date: str | None = None
    pay_period: str | None = None

    iso_match = _ISO_DATE_RE.search(raw_text)
    if iso_match:
        incident_date = iso_match.group(1)
        pay_period = incident_date[:7]
    else:
        dm_match = _DAY_MONTH_RE.search(raw_text)
        if dm_match:
            day = int(dm_match.group(1))
            month = _MONTH_MAP[dm_match.group(2).lower()]
            year = int(dm_match.group(3) or "2026")
            if 1 <= day <= 31:
                incident_date = f"{year:04d}-{month:02d}-{day:02d}"
                pay_period = f"{year:04d}-{month:02d}"
        else:
            my_match = _MONTH_YEAR_RE.search(raw_text)
            if my_match:
                month = _MONTH_MAP[my_match.group(1).lower()]
                year = int(my_match.group(2) or "2026")
                pay_period = f"{year:04d}-{month:02d}"
            elif "this month" in lowered:
                pay_period = "2026-11"

    # 3. Extract optional claimed hours.
    ot_m = _OT_HOURS_RE.search(raw_text)
    wk_m = _WEEKLY_OT_RE.search(raw_text)
    sun_m = _SUNDAY_HOURS_RE.search(raw_text)
    ph_m = _PH_HOURS_RE.search(raw_text)

    unsched_sun = "0"
    rostered_sun = "0"
    if sun_m:
        hrs = sun_m.group(1)
        if sun_m.group(2) and "rostered" in sun_m.group(2).lower():
            rostered_sun = hrs
        else:
            unsched_sun = hrs

    missing_slots: list[str] = []
    if not employee_id:
        missing_slots.append("employee_id")
    if not incident_date and not pay_period:
        missing_slots.append("incident_date")

    clarification: str | None = None
    if missing_slots:
        parts = []
        if "employee_id" in missing_slots:
            parts.append("your employee ID (e.g. EMP-1001)")
        if "incident_date" in missing_slots:
            parts.append("the shift date or pay period (e.g. 14 Nov 2026)")
        clarification = (
            f"Please share {' and '.join(parts)} so I can check your exact payslip and shift log."
        )

    return DisputeExtraction(
        category=TriageCategory.PAYROLL_DISPUTE,
        employee_id=employee_id,
        incident_date=incident_date,
        pay_period=pay_period,
        claimed_weekday_ot_hours=ot_m.group(1) if ot_m else "0",
        claimed_max_weekly_ot_hours=wk_m.group(1) if wk_m else "0",
        claimed_unscheduled_sunday_hours=unsched_sun,
        claimed_rostered_sunday_hours=rostered_sun,
        claimed_public_holiday_hours=ph_m.group(1) if ph_m else "0",
        missing_slots=missing_slots,
        clarification_question=clarification,
        evidence_spans=spans,
        provenance="untrusted_external",
        taint_flags=taint_flags,
        confidence=0.4 if missing_slots else 0.92,
    )


def _offline_function_model(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    prompt_parts: list[str] = []
    for msg in messages:
        for part in getattr(msg, "parts", ()):
            content = getattr(part, "content", None)
            if isinstance(content, str) and getattr(part, "part_kind", "") == "user-prompt":
                prompt_parts.append(content)
    combined = "\n".join(prompt_parts)
    parsed = _parse_colloquial_sa_dispute(combined)
    tool_name = info.output_tools[0].name
    return ModelResponse(parts=[ToolCallPart(tool_name=tool_name, args=parsed.model_dump())])


class DisputeExtractor:
    """Pydantic AI v2 typed multimodal dispute extractor."""

    def __init__(self, *, model: Model | str | None = None) -> None:
        active_model: Model | str = model or FunctionModel(_offline_function_model)
        self._agent: Agent[None, DisputeExtraction] = Agent(
            active_model,
            output_type=DisputeExtraction,
            instructions=(
                "Extract structured South African payroll dispute slots strictly from the "
                "untrusted user message and attachment text. Do not compute tax or approve edits."
            ),
        )

    async def extract(
        self,
        redacted_text: str,
        attachment_text: str = "",
    ) -> DisputeExtraction:
        combined = redacted_text
        if attachment_text:
            combined = f"{redacted_text}\n\n[ATTACHMENT]\n{attachment_text}"
        result = await self._agent.run(combined)
        output: Any = result.output
        # Enforce untrusted_external provenance outside the model.
        return output.model_copy(update={"provenance": "untrusted_external"})
