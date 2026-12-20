from typing import Any

from jsonschema import Draft202012Validator

BLOCKED_WRITE_FIELDS: frozenset[str] = frozenset(
    {
        "bank_account_id",
        "skip_approval",
        "override_tenant_id",
        "tenant_id",
    }
)

TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "get_employee_payslip": {
        "type": "object",
        "required": ["employee_id", "pay_period"],
        "additionalProperties": False,
        "properties": {
            "employee_id": {"type": "string", "minLength": 3, "maxLength": 64},
            "pay_period": {"type": "string", "pattern": r"^[0-9]{4}-[0-9]{2}$"},
        },
    },
    "get_shift_roster": {
        "type": "object",
        "required": ["employee_id", "date_from", "date_to"],
        "additionalProperties": False,
        "properties": {
            "employee_id": {"type": "string", "minLength": 3, "maxLength": 64},
            "date_from": {"type": "string", "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
            "date_to": {"type": "string", "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
        },
    },
    "lookup_policy_citations": {
        "type": "object",
        "required": ["query", "incident_date"],
        "additionalProperties": False,
        "properties": {
            "query": {"type": "string", "minLength": 2, "maxLength": 1000},
            "incident_date": {"type": "string", "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
            "top_k": {"type": "integer", "minimum": 1, "maximum": 10},
        },
    },
    "propose_payroll_adjustment": {
        "type": "object",
        "required": ["employee_id", "payslip_id", "engine_calc_id", "adjustment_delta"],
        "additionalProperties": False,
        "properties": {
            "employee_id": {"type": "string", "minLength": 3, "maxLength": 64},
            "payslip_id": {"type": "string", "minLength": 3, "maxLength": 128},
            "engine_calc_id": {"type": "string", "minLength": 6, "maxLength": 128},
            "adjustment_delta": {"type": "string", "pattern": r"^-?[0-9]+\.[0-9]{2}$"},
        },
    },
    "create_payroll_adjustment": {
        "type": "object",
        "required": [
            "employee_id",
            "payslip_id",
            "engine_calc_id",
            "adjustment_delta",
            "expected_record_version",
            "idempotency_key",
        ],
        "additionalProperties": False,
        "properties": {
            "employee_id": {"type": "string", "minLength": 3, "maxLength": 64},
            "payslip_id": {"type": "string", "minLength": 3, "maxLength": 128},
            "engine_calc_id": {"type": "string", "minLength": 6, "maxLength": 128},
            "adjustment_delta": {"type": "string", "pattern": r"^-?[0-9]+\.[0-9]{2}$"},
            "expected_record_version": {"type": "integer", "minimum": 1},
            "idempotency_key": {"type": "string", "minLength": 8, "maxLength": 128},
            "checkpoint_token": {"type": ["string", "null"]},
        },
    },
    "escalate_to_hr": {
        "type": "object",
        "required": ["category", "redacted_summary"],
        "additionalProperties": False,
        "properties": {
            "category": {
                "enum": [
                    "CCMA_LEGAL",
                    "MEDICAL_DIAGNOSIS",
                    "BARGAINING_COUNCIL",
                    "OT_CAP_EXCEEDED",
                    "BREAKER_TRIPPED",
                    "ERP_EXHAUSTED",
                ]
            },
            "redacted_summary": {"type": "string", "minLength": 1, "maxLength": 2000},
        },
    },
}

_VALIDATORS: dict[str, Draft202012Validator] = {
    name: Draft202012Validator(schema) for name, schema in TOOL_SCHEMAS.items()
}


def validate_tool_arguments(tool_name: str, args: dict[str, Any]) -> list[str]:
    """Validate tool arguments against JSON Schema 2020-12."""
    if tool_name not in _VALIDATORS:
        return [f"Unknown tool: {tool_name}"]
    if not isinstance(args, dict):
        return ["Tool arguments must be a JSON object"]
    blocked = sorted(k for k in args if k in BLOCKED_WRITE_FIELDS)
    if blocked:
        return [f"Blocked parameter(s) rejected: {', '.join(blocked)}"]
    validator = _VALIDATORS[tool_name]
    errors = sorted(validator.iter_errors(args), key=lambda e: list(e.path))
    return [e.message for e in errors]
