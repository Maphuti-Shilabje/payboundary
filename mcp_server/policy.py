from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Protocol

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from backend.privacy.redactor import PIIRedactor
from engine.params import AUTO_APPROVE_MAX_ZAR
from mcp_server.schemas import TOOL_SCHEMAS, validate_tool_arguments
from mcp_server.tokens import (
    CallerContext,
    InvalidCallerTokenError,
    InvalidCheckpointTokenError,
    verify_caller_token,
    verify_checkpoint_token,
)


@dataclass(frozen=True)
class EngineCalculationRecord:
    engine_calc_id: str
    run_id: str
    tenant_id: str
    employee_id: str
    payslip_id: str
    erp_record_version: int
    gross_delta: Decimal
    paye_delta: Decimal
    uif_delta: Decimal
    adjustment_delta: Decimal
    requires_hitl: bool
    rule_ids: tuple[str, ...]
    compliance_flags: tuple[str, ...]
    diff_payload: dict[str, Any]


class AuditStore(Protocol):
    def append(
        self,
        *,
        run_id: str,
        tenant_id: str,
        tool_name: str,
        decision: str,
        denial_reason: str | None,
        taint_status: str,
        redacted_args: dict[str, Any],
    ) -> int: ...


class NonceStore(Protocol):
    def consume(
        self,
        *,
        jti: str,
        run_id: str,
        tenant_id: str,
        manager_id: str,
        expires_at: datetime,
    ) -> bool: ...


class EngineCalcStore(Protocol):
    def save(self, record: EngineCalculationRecord) -> None: ...

    def get(self, engine_calc_id: str) -> EngineCalculationRecord | None: ...


class HREscalationStore(Protocol):
    def create(
        self,
        *,
        run_id: str,
        tenant_id: str,
        category: str,
        redacted_summary: str,
    ) -> str: ...


class PolicyRetriever(Protocol):
    def search(
        self,
        query: str,
        *,
        tenant_id: str,
        incident_date: date,
        top_k: int = 5,
    ) -> list[Any]: ...


class ERPConflictError(Exception):
    def __init__(self, current_record_version: int, current_payslip: dict[str, Any]) -> None:
        super().__init__(f"Stale record conflict (current version {current_record_version})")
        self.current_record_version = current_record_version
        self.current_payslip = current_payslip


class ERPNotFoundError(Exception):
    pass


class ERPToolClient(Protocol):
    def get_employee_owner(self, employee_id: str) -> str | None: ...

    def get_payslip(self, tenant_id: str, employee_id: str, pay_period: str) -> dict[str, Any]: ...

    def get_shifts(
        self,
        tenant_id: str,
        employee_id: str,
        date_from: date,
        date_to: date,
    ) -> list[dict[str, Any]]: ...

    def create_adjustment(
        self,
        *,
        tenant_id: str,
        idempotency_key: str,
        expected_record_version: int,
        adjustment_id: str,
        employee_id: str,
        payslip_id: str,
        run_id: str,
        gross_delta: Decimal,
        paye_delta: Decimal,
        uif_delta: Decimal,
        net_delta: Decimal,
        overtime_delta: Decimal,
        sunday_holiday_delta: Decimal,
        rule_ids: list[str],
        approved_by: str | None,
    ) -> tuple[int, dict[str, Any]]: ...


_DB_DENIAL_REASONS: frozenset[str] = frozenset(
    {
        "TENANT_SCOPE_DENIED",
        "HITL_REQUIRED",
        "TAINT_DENIED",
        "INVALID_CHECKPOINT_TOKEN",
        "STALE_RECORD_CONFLICT",
    }
)


class CapabilityPolicyProxy:
    """Framework-free capability policy proxy enforcing TB-2 -> TB-3 invariants.

    Holds ONLY the Ed25519 verification public key (never the signing key).
    """

    def __init__(
        self,
        *,
        audit_store: AuditStore,
        nonce_store: NonceStore,
        calc_store: EngineCalcStore,
        erp_client: ERPToolClient,
        retriever: PolicyRetriever,
        hr_store: HREscalationStore,
        hitl_public_key: Ed25519PublicKey,
        caller_token_secret: str,
        redactor: PIIRedactor | None = None,
    ) -> None:
        self._audit = audit_store
        self._nonces = nonce_store
        self._calcs = calc_store
        self._erp = erp_client
        self._retriever = retriever
        self._hr = hr_store
        self._hitl_pub = hitl_public_key
        self._caller_secret = caller_token_secret
        self._redactor = redactor or PIIRedactor()

    def _deny(
        self,
        *,
        caller: CallerContext | None,
        tool_name: str,
        error_code: str,
        message: str,
        args: dict[str, Any],
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        scrubbed_args, _ = self._redactor.redact_payload(args)
        audit_id = 0
        if caller is not None:
            taint = ",".join(caller.provenance_flags) if caller.provenance_flags else "clean"
            db_reason = error_code if error_code in _DB_DENIAL_REASONS else None
            audit_args = scrubbed_args if isinstance(scrubbed_args, dict) else {}
            if db_reason is None:
                audit_args = {**audit_args, "__error_code__": error_code}
            audit_id = self._audit.append(
                run_id=caller.run_id,
                tenant_id=caller.tenant_id,
                tool_name=tool_name,
                decision="DENY",
                denial_reason=db_reason,
                taint_status=taint,
                redacted_args=audit_args,
            )
        payload: dict[str, Any] = {
            "ok": False,
            "error_code": error_code,
            "message": message,
            "audit_id": audit_id,
            "erp_mutated": False,
        }
        if extra:
            payload.update(extra)
        return payload

    def _allow(
        self,
        *,
        caller: CallerContext,
        tool_name: str,
        args: dict[str, Any],
        result: Any,
        erp_mutated: bool = False,
    ) -> dict[str, Any]:
        scrubbed_args, _ = self._redactor.redact_payload(args)
        scrubbed_result, _ = self._redactor.redact_payload(result)
        taint = ",".join(caller.provenance_flags) if caller.provenance_flags else "clean"
        audit_id = self._audit.append(
            run_id=caller.run_id,
            tenant_id=caller.tenant_id,
            tool_name=tool_name,
            decision="ALLOW",
            denial_reason=None,
            taint_status=taint,
            redacted_args=scrubbed_args if isinstance(scrubbed_args, dict) else {},
        )
        return {
            "ok": True,
            "audit_id": audit_id,
            "erp_mutated": erp_mutated,
            "result": scrubbed_result,
        }

    def execute_tool(
        self,
        tool_name: str,
        args: dict[str, Any],
        caller_token: str,
    ) -> dict[str, Any]:
        # 1. Verify signed caller token outside the LLM.
        try:
            caller = verify_caller_token(self._caller_secret, caller_token)
        except InvalidCallerTokenError as exc:
            return self._deny(
                caller=None,
                tool_name=tool_name,
                error_code="TENANT_SCOPE_DENIED",
                message=str(exc),
                args=args if isinstance(args, dict) else {},
            )

        # 2. Enforce closed tool catalogue (blocks bulk dumps / unknown tools).
        if tool_name not in TOOL_SCHEMAS:
            return self._deny(
                caller=caller,
                tool_name=tool_name,
                error_code="TENANT_SCOPE_DENIED",
                message=f"Tool '{tool_name}' is not permitted",
                args=args if isinstance(args, dict) else {},
            )

        # 3. Validate JSON Schema 2020-12 (additionalProperties: false, blocked fields).
        validation_errors = validate_tool_arguments(tool_name, args)
        if validation_errors:
            return self._deny(
                caller=caller,
                tool_name=tool_name,
                error_code="TAINT_DENIED",
                message=f"Schema policy rejected call: {'; '.join(validation_errors)}",
                args=args if isinstance(args, dict) else {},
            )

        # 4. Enforce tenant ownership for any referenced employee_id.
        emp_id = args.get("employee_id")
        if emp_id:
            owner = self._erp.get_employee_owner(emp_id)
            if owner is not None and owner != caller.tenant_id:
                return self._deny(
                    caller=caller,
                    tool_name=tool_name,
                    error_code="TENANT_SCOPE_DENIED",
                    message=f"Cross-tenant access denied for employee {emp_id}",
                    args=args,
                )

        # 5. Dispatch validated tool calls.
        if tool_name == "get_employee_payslip":
            try:
                payslip = self._erp.get_payslip(
                    caller.tenant_id, args["employee_id"], args["pay_period"]
                )
            except ERPNotFoundError:
                return self._deny(
                    caller=caller,
                    tool_name=tool_name,
                    error_code="TENANT_SCOPE_DENIED",
                    message="Payslip not found within authenticated tenant scope",
                    args=args,
                )
            except RuntimeError as exc:
                code = (
                    "BREAKER_TRIPPED"
                    if "breaker" in type(exc).__name__.lower()
                    else "ERP_EXHAUSTED"
                )
                return self._deny(
                    caller=caller,
                    tool_name=tool_name,
                    error_code=code,
                    message=str(exc),
                    args=args,
                )
            return self._allow(caller=caller, tool_name=tool_name, args=args, result=payslip)

        if tool_name == "get_shift_roster":
            try:
                shifts = self._erp.get_shifts(
                    caller.tenant_id,
                    args["employee_id"],
                    date.fromisoformat(args["date_from"]),
                    date.fromisoformat(args["date_to"]),
                )
            except RuntimeError as exc:
                code = (
                    "BREAKER_TRIPPED"
                    if "breaker" in type(exc).__name__.lower()
                    else "ERP_EXHAUSTED"
                )
                return self._deny(
                    caller=caller,
                    tool_name=tool_name,
                    error_code=code,
                    message=str(exc),
                    args=args,
                )
            return self._allow(
                caller=caller,
                tool_name=tool_name,
                args=args,
                result={"tenant_id": caller.tenant_id, "shifts": shifts},
            )

        if tool_name == "lookup_policy_citations":
            citations = self._retriever.search(
                args["query"],
                tenant_id=caller.tenant_id,
                incident_date=date.fromisoformat(args["incident_date"]),
                top_k=int(args.get("top_k", 5)),
            )
            serialized = [
                c.model_dump(mode="json") if hasattr(c, "model_dump") else c for c in citations
            ]
            return self._allow(
                caller=caller,
                tool_name=tool_name,
                args=args,
                result={"citations": serialized},
            )

        if tool_name == "propose_payroll_adjustment":
            calc = self._calcs.get(args["engine_calc_id"])
            if calc is None or not self._calc_matches(calc, caller, args):
                return self._deny(
                    caller=caller,
                    tool_name=tool_name,
                    error_code="TAINT_DENIED",
                    message="Proposal rejected: missing or mismatched pure-Python engine_calc_id",
                    args=args,
                )
            return self._allow(
                caller=caller,
                tool_name=tool_name,
                args=args,
                result={
                    "engine_calc_id": calc.engine_calc_id,
                    "adjustment_delta": f"{calc.adjustment_delta:.2f}",
                    "requires_hitl": calc.requires_hitl
                    or abs(calc.adjustment_delta) > AUTO_APPROVE_MAX_ZAR,
                    "diff_payload": calc.diff_payload,
                },
            )

        if tool_name == "escalate_to_hr":
            scrubbed_summary = self._redactor.redact(args["redacted_summary"]).redacted_text
            esc_id = self._hr.create(
                run_id=caller.run_id,
                tenant_id=caller.tenant_id,
                category=args["category"],
                redacted_summary=scrubbed_summary,
            )
            return self._allow(
                caller=caller,
                tool_name=tool_name,
                args=args,
                result={"escalation_id": esc_id, "category": args["category"]},
                erp_mutated=False,
            )

        # create_payroll_adjustment
        return self._handle_create_adjustment(caller, args)

    @staticmethod
    def _calc_matches(
        calc: EngineCalculationRecord,
        caller: CallerContext,
        args: dict[str, Any],
    ) -> bool:
        return (
            calc.tenant_id == caller.tenant_id
            and calc.run_id == caller.run_id
            and calc.employee_id == args["employee_id"]
            and calc.payslip_id == args["payslip_id"]
            and Decimal(str(calc.adjustment_delta)) == Decimal(str(args["adjustment_delta"]))
        )

    def _handle_create_adjustment(
        self,
        caller: CallerContext,
        args: dict[str, Any],
    ) -> dict[str, Any]:
        tool_name = "create_payroll_adjustment"

        # Verify pure-Python calculation binding (blocks tainted / arbitrary amounts).
        calc = self._calcs.get(args["engine_calc_id"])
        if calc is None or not self._calc_matches(calc, caller, args):
            return self._deny(
                caller=caller,
                tool_name=tool_name,
                error_code="TAINT_DENIED",
                message=(
                    "Write rejected: parameters lack verified pure-Python engine_calc_id binding"
                ),
                args=args,
            )

        delta = Decimal(str(args["adjustment_delta"]))
        expected_ver = int(args["expected_record_version"])
        needs_hitl = abs(delta) > AUTO_APPROVE_MAX_ZAR or calc.requires_hitl
        checkpoint_token = args.get("checkpoint_token")
        approved_by: str | None = None

        if checkpoint_token is not None:
            try:
                claims = verify_checkpoint_token(
                    self._hitl_pub,
                    checkpoint_token,
                    expected_run_id=caller.run_id,
                    expected_tenant_id=caller.tenant_id,
                    expected_employee_id=args["employee_id"],
                    expected_payslip_id=args["payslip_id"],
                    expected_engine_calc_id=args["engine_calc_id"],
                    expected_adjustment_delta=delta,
                    expected_erp_record_version=expected_ver,
                )
            except InvalidCheckpointTokenError as exc:
                return self._deny(
                    caller=caller,
                    tool_name=tool_name,
                    error_code="INVALID_CHECKPOINT_TOKEN",
                    message=str(exc),
                    args=args,
                )

            consumed = self._nonces.consume(
                jti=claims.jti,
                run_id=claims.run_id,
                tenant_id=claims.tenant_id,
                manager_id=claims.manager_id,
                expires_at=datetime.fromtimestamp(claims.exp, tz=UTC),
            )
            if not consumed:
                return self._deny(
                    caller=caller,
                    tool_name=tool_name,
                    error_code="INVALID_CHECKPOINT_TOKEN",
                    message="Checkpoint token nonce has already been consumed",
                    args=args,
                )
            approved_by = claims.manager_id
        elif needs_hitl:
            return self._deny(
                caller=caller,
                tool_name=tool_name,
                error_code="HITL_REQUIRED",
                message=(
                    f"Adjustment delta {delta:.2f} requires a signed manager HITL checkpoint token"
                ),
                args=args,
            )

        diff = calc.diff_payload or {}
        ot_delta = Decimal(str(diff.get("overtime_delta", "0.00")))
        sh_delta = Decimal(str(diff.get("sunday_holiday_delta", "0.00")))
        adj_id = f"ADJ-{caller.run_id[:8]}-{calc.engine_calc_id[-6:]}"

        try:
            status_code, erp_payload = self._erp.create_adjustment(
                tenant_id=caller.tenant_id,
                idempotency_key=args["idempotency_key"],
                expected_record_version=expected_ver,
                adjustment_id=adj_id,
                employee_id=args["employee_id"],
                payslip_id=args["payslip_id"],
                run_id=caller.run_id,
                gross_delta=calc.gross_delta,
                paye_delta=calc.paye_delta,
                uif_delta=calc.uif_delta,
                net_delta=calc.adjustment_delta,
                overtime_delta=ot_delta,
                sunday_holiday_delta=sh_delta,
                rule_ids=list(calc.rule_ids),
                approved_by=approved_by,
            )
        except ERPConflictError as exc:
            return self._deny(
                caller=caller,
                tool_name=tool_name,
                error_code="STALE_RECORD_CONFLICT",
                message=str(exc),
                args=args,
                extra={
                    "current_record_version": exc.current_record_version,
                    "current_payslip": exc.current_payslip,
                },
            )
        except RuntimeError as exc:
            code = (
                "BREAKER_TRIPPED"
                if "breaker" in type(exc).__name__.lower()
                else "ERP_EXHAUSTED"
            )
            return self._deny(
                caller=caller,
                tool_name=tool_name,
                error_code=code,
                message=str(exc),
                args=args,
            )

        erp_mutated = status_code == 201
        return self._allow(
            caller=caller,
            tool_name=tool_name,
            args=args,
            result=erp_payload,
            erp_mutated=erp_mutated,
        )
