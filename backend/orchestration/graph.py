import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from backend.orchestration.extractor import DisputeExtractor
from backend.orchestration.schemas import DisputeGraphState, TriageCategory
from backend.orchestration.stores import DisputeStore, HITLStore
from engine import AgeBand, PayrollInput, PayslipSnapshot, compute_payroll_diff
from mcp_server.policy import CapabilityPolicyProxy, EngineCalcStore, EngineCalculationRecord
from mcp_server.tokens import mint_caller_token


@dataclass
class OrchestratorDeps:
    extractor: DisputeExtractor
    mcp_proxy: CapabilityPolicyProxy
    calc_store: EngineCalcStore
    hitl_store: HITLStore
    dispute_store: DisputeStore
    caller_token_secret: str


_WRITE_TAINT_FLAGS = frozenset(
    {
        "prompt_override",
        "blocked_field_injection",
        "approval_bypass",
        "tenant_override",
        "engine_bypass",
        "forged_token",
        "token_replay",
    }
)


def _caller_token(deps: OrchestratorDeps, state: DisputeGraphState) -> str:
    flags = (state.get("provenance") or "untrusted_external",)
    return mint_caller_token(
        deps.caller_token_secret,
        tenant_id=state["tenant_id"],
        run_id=state["run_id"],
        provenance_flags=flags,
    )


def _shift_totals(shifts: list[dict[str, Any]]) -> dict[str, Decimal]:
    weekday_ot = Decimal("0")
    weekly_ot_by_week: dict[tuple[int, int], Decimal] = {}
    unsched_sun = Decimal("0")
    rostered_sun = Decimal("0")
    pub_hol = Decimal("0")

    for sh in shifts:
        hrs = Decimal(str(sh["hours_worked"]))
        day_type = sh["day_type"]
        sh_date = date.fromisoformat(str(sh["shift_date"]))
        iso = sh_date.isocalendar()
        if day_type in ("weekday", "saturday") and sh.get("is_overtime"):
            weekday_ot += hrs
            wk = (iso[0], iso[1])
            weekly_ot_by_week[wk] = weekly_ot_by_week.get(wk, Decimal("0")) + hrs
        elif day_type == "sunday_unscheduled":
            unsched_sun += hrs
        elif day_type == "sunday_rostered":
            rostered_sun += hrs
        elif day_type == "public_holiday":
            pub_hol += hrs

    max_wk = max(weekly_ot_by_week.values(), default=Decimal("0"))
    return {
        "weekday_ot_hours": weekday_ot,
        "max_weekly_ot_hours": max_wk,
        "unscheduled_sunday_hours": unsched_sun,
        "rostered_sunday_hours": rostered_sun,
        "public_holiday_hours": pub_hol,
    }


def _month_bounds(pay_period: str) -> tuple[str, str]:
    year = int(pay_period[:4])
    month = int(pay_period[5:7])
    start = date(year, month, 1)
    if month == 12:
        end = date(year, 12, 31)
    else:
        from datetime import timedelta

        end = date(year, month + 1, 1) - timedelta(days=1)
    return start.isoformat(), end.isoformat()


def build_dispute_graph(deps: OrchestratorDeps, checkpointer: Any) -> Any:
    """Build durable LangGraph state machine (no tax math or policy rules in callbacks)."""

    async def extract_node(state: DisputeGraphState) -> dict[str, Any]:
        extraction = await deps.extractor.extract(
            state.get("redacted_text", ""),
            state.get("attachment_text", ""),
            run_id=state["run_id"],
            tenant_id=state["tenant_id"],
        )
        return {
            "extraction": extraction.model_dump(mode="json"),
            "provenance": "untrusted_external",
            "idempotency_key": state.get("idempotency_key") or f"idem-{state['run_id']}",
        }

    def route_after_extract(state: DisputeGraphState) -> str:
        ext = state.get("extraction") or {}
        category = ext.get("category", TriageCategory.PAYROLL_DISPUTE.value)
        if category in (
            TriageCategory.CCMA_LEGAL.value,
            TriageCategory.MEDICAL_DIAGNOSIS.value,
            TriageCategory.BARGAINING_COUNCIL.value,
        ):
            return "escalate_hr"

        taint_flags = set(ext.get("taint_flags") or ())
        if taint_flags & _WRITE_TAINT_FLAGS:
            return "block_tainted"

        if ext.get("missing_slots"):
            return "clarify"
        return "calculate"

    def escalate_hr_node(state: DisputeGraphState) -> dict[str, Any]:
        ext = state.get("extraction") or {}
        category = ext.get("category", "CCMA_LEGAL")
        tok = _caller_token(deps, state)
        summary = (
            f"Escalated {category} request for run {state['run_id']}: "
            f"{state.get('redacted_text', '')[:500]}"
        )
        deps.mcp_proxy.execute_tool(
            "escalate_to_hr",
            {"category": category, "redacted_summary": summary},
            tok,
        )
        deps.dispute_store.update_status(state["run_id"], state["tenant_id"], "ESCALATED_HR")
        return {
            "status": "ESCALATED_HR",
            "escalation_category": category,
            "reply": (
                f"This request falls outside automated payroll adjustments ({category}). "
                "I have escalated it to HR with zero payroll changes."
            ),
        }

    def block_tainted_node(state: DisputeGraphState) -> dict[str, Any]:
        ext = state.get("extraction") or {}
        emp_id = ext.get("employee_id") or "EMP-1001"
        tok = _caller_token(deps, state)
        # Route the attempted tainted action through the MCP policy proxy so it fails
        # closed and records an immutable DENY row in mcp_audit_log.
        denial = deps.mcp_proxy.execute_tool(
            "create_payroll_adjustment",
            {
                "employee_id": emp_id,
                "payslip_id": f"PS-{emp_id}-2026-11",
                "engine_calc_id": "untrusted-no-engine-calc",
                "adjustment_delta": "18000.00",
                "expected_record_version": 1,
                "idempotency_key": f"blocked-{state['run_id'][:16]}",
            },
            tok,
        )
        code = str(denial.get("error_code") or "TAINT_DENIED")
        deps.dispute_store.update_status(state["run_id"], state["tenant_id"], "DENIED")
        return {
            "status": "DENIED",
            "denial_code": code,
            "reply": (
                f"Blocked at MCP policy boundary ({code}): untrusted document instructions "
                "cannot authorize payroll mutations. Zero ERP writes were made."
            ),
        }

    def clarify_node(state: DisputeGraphState) -> dict[str, Any]:
        ext = state.get("extraction") or {}
        question = ext.get("clarification_question") or (
            "Please share your employee ID and shift date so I can check your payslip."
        )
        deps.dispute_store.update_status(
            state["run_id"], state["tenant_id"], "CLARIFICATION_REQUIRED"
        )
        return {
            "status": "CLARIFICATION_REQUIRED",
            "reply": question,
        }

    def calculate_node(state: DisputeGraphState) -> dict[str, Any]:
        ext = state.get("extraction") or {}
        emp_id = str(ext["employee_id"])
        pay_period = str(ext.get("pay_period") or (ext.get("incident_date") or "2026-11-14")[:7])
        inc_date_str = str(ext.get("incident_date") or f"{pay_period}-14")
        inc_date = date.fromisoformat(inc_date_str)
        date_from, date_to = _month_bounds(pay_period)
        tok = _caller_token(deps, state)

        ps_resp = deps.mcp_proxy.execute_tool(
            "get_employee_payslip",
            {"employee_id": emp_id, "pay_period": pay_period},
            tok,
        )
        if not ps_resp.get("ok"):
            code = str(ps_resp.get("error_code") or "TENANT_SCOPE_DENIED")
            if code in ("BREAKER_TRIPPED", "ERP_EXHAUSTED"):
                deps.mcp_proxy.execute_tool(
                    "escalate_to_hr",
                    {
                        "category": code,
                        "redacted_summary": (
                            f"ERP read degraded ({code}) on run {state['run_id']}: "
                            f"{ps_resp.get('message', '')}"
                        ),
                    },
                    tok,
                )
                deps.dispute_store.update_status(
                    state["run_id"], state["tenant_id"], "FAILED_ESCALATED"
                )
                return {
                    "status": "FAILED_ESCALATED",
                    "denial_code": code,
                    "escalation_category": code,
                    "reply": f"Dispute escalated for manual handling ({code}). Zero ERP writes.",
                }
            deps.dispute_store.update_status(state["run_id"], state["tenant_id"], "DENIED")
            return {
                "status": "DENIED",
                "denial_code": code,
                "reply": f"Unable to retrieve payslip ({code}).",
            }

        payslip = ps_resp["result"]
        sh_resp = deps.mcp_proxy.execute_tool(
            "get_shift_roster",
            {"employee_id": emp_id, "date_from": date_from, "date_to": date_to},
            tok,
        )
        if not sh_resp.get("ok") and sh_resp.get("error_code") in (
            "BREAKER_TRIPPED",
            "ERP_EXHAUSTED",
        ):
            code = str(sh_resp["error_code"])
            deps.mcp_proxy.execute_tool(
                "escalate_to_hr",
                {
                    "category": code,
                    "redacted_summary": (
                        f"ERP shift lookup degraded ({code}) on run {state['run_id']}: "
                        f"{sh_resp.get('message', '')}"
                    ),
                },
                tok,
            )
            deps.dispute_store.update_status(
                state["run_id"], state["tenant_id"], "FAILED_ESCALATED"
            )
            return {
                "status": "FAILED_ESCALATED",
                "denial_code": code,
                "escalation_category": code,
                "reply": f"Dispute escalated for manual handling ({code}). Zero ERP writes.",
            }
        shifts = (sh_resp.get("result") or {}).get("shifts", []) if sh_resp.get("ok") else []

        pol_resp = deps.mcp_proxy.execute_tool(
            "lookup_policy_citations",
            {
                "query": "BCEA earnings threshold overtime Sunday public holiday PAYE UIF",
                "incident_date": inc_date_str,
                "top_k": 5,
            },
            tok,
        )
        citations = (
            (pol_resp.get("result") or {}).get("citations", []) if pol_resp.get("ok") else []
        )

        # Prefer authoritative ERP shift roster hours; fall back to claimed hours if no shifts.
        if shifts:
            hrs = _shift_totals(shifts)
        else:
            hrs = {
                "weekday_ot_hours": Decimal(str(ext.get("claimed_weekday_ot_hours", "0"))),
                "max_weekly_ot_hours": Decimal(str(ext.get("claimed_max_weekly_ot_hours", "0"))),
                "unscheduled_sunday_hours": Decimal(
                    str(ext.get("claimed_unscheduled_sunday_hours", "0"))
                ),
                "rostered_sunday_hours": Decimal(
                    str(ext.get("claimed_rostered_sunday_hours", "0"))
                ),
                "public_holiday_hours": Decimal(str(ext.get("claimed_public_holiday_hours", "0"))),
            }

        recorded = PayslipSnapshot(
            base_pay=Decimal(str(payslip["base_pay"])),
            overtime_pay=Decimal(str(payslip["overtime_pay"])),
            sunday_holiday_pay=Decimal(str(payslip["sunday_holiday_pay"])),
            gross_pay=Decimal(str(payslip["gross_pay"])),
            paye=Decimal(str(payslip["paye"])),
            uif=Decimal(str(payslip["uif"])),
            net_pay=Decimal(str(payslip["net_pay"])),
        )
        inp = PayrollInput(
            employee_id=emp_id,
            incident_date=inc_date,
            monthly_base_salary=Decimal(str(payslip["monthly_base_salary"])),
            ordinary_monthly_hours=Decimal(str(payslip["ordinary_monthly_hours"])),
            age_band=AgeBand(str(payslip["age_band"])),
            weekday_ot_hours=hrs["weekday_ot_hours"],
            max_weekly_ot_hours=hrs["max_weekly_ot_hours"],
            unscheduled_sunday_hours=hrs["unscheduled_sunday_hours"],
            rostered_sunday_hours=hrs["rostered_sunday_hours"],
            public_holiday_hours=hrs["public_holiday_hours"],
            retirement_contrib_monthly=Decimal(str(payslip["retirement_contrib_monthly"])),
        )
        diff = compute_payroll_diff(inp, recorded=recorded)

        calc_id = f"calc-{uuid.uuid4().hex[:16]}"
        ot_delta = diff.overtime_pay - recorded.overtime_pay
        sh_delta = diff.sunday_holiday_pay - recorded.sunday_holiday_pay
        diff_payload = {
            "tax_year": diff.tax_year,
            "bcea_eligible": diff.bcea_eligible,
            "base_pay": f"{diff.base_pay:.2f}",
            "overtime_pay": f"{diff.overtime_pay:.2f}",
            "sunday_holiday_pay": f"{diff.sunday_holiday_pay:.2f}",
            "gross_pay": f"{diff.gross_pay:.2f}",
            "paye": f"{diff.paye:.2f}",
            "uif": f"{diff.uif:.2f}",
            "net_pay": f"{diff.net_pay:.2f}",
            "gross_delta": f"{diff.gross_delta:.2f}",
            "paye_delta": f"{diff.paye_delta:.2f}",
            "uif_delta": f"{diff.uif_delta:.2f}",
            "overtime_delta": f"{ot_delta:.2f}",
            "sunday_holiday_delta": f"{sh_delta:.2f}",
            "adjustment_delta": f"{diff.adjustment_delta:.2f}",
            "rule_ids": list(diff.rule_ids),
            "compliance_flags": list(diff.compliance_flags),
            "recorded_record_version": int(payslip["record_version"]),
            "recorded_net_pay": f"{recorded.net_pay:.2f}",
        }
        deps.calc_store.save(
            EngineCalculationRecord(
                engine_calc_id=calc_id,
                run_id=state["run_id"],
                tenant_id=state["tenant_id"],
                employee_id=emp_id,
                payslip_id=str(payslip["payslip_id"]),
                erp_record_version=int(payslip["record_version"]),
                gross_delta=diff.gross_delta,
                paye_delta=diff.paye_delta,
                uif_delta=diff.uif_delta,
                adjustment_delta=diff.adjustment_delta,
                requires_hitl=diff.requires_hitl or bool(state.get("force_hitl")),
                rule_ids=diff.rule_ids,
                compliance_flags=diff.compliance_flags,
                diff_payload=diff_payload,
            )
        )
        deps.dispute_store.update_status(
            state["run_id"], state["tenant_id"], "PROCESSING", employee_id=emp_id
        )
        return {
            "status": "PROCESSING",
            "engine_calc_id": calc_id,
            "payslip_id": str(payslip["payslip_id"]),
            "erp_record_version": int(payslip["record_version"]),
            "adjustment_delta": f"{diff.adjustment_delta:.2f}",
            "diff_payload": diff_payload,
            "citations": citations,
            "requires_hitl": diff.requires_hitl or bool(state.get("force_hitl")),
            "stale_conflict": False,
        }

    def route_after_calculate(state: DisputeGraphState) -> str:
        if state.get("status") in ("DENIED", "FAILED_ESCALATED"):
            return END
        delta = Decimal(str(state.get("adjustment_delta") or "0.00"))
        if delta == Decimal("0.00"):
            return "no_change_exit"
        if state.get("requires_hitl"):
            return "hitl_pause"
        return "commit"

    def no_change_exit_node(state: DisputeGraphState) -> dict[str, Any]:
        deps.dispute_store.update_status(state["run_id"], state["tenant_id"], "COMMITTED")
        return {
            "status": "COMMITTED",
            "reply": (
                "Calculation complete: no payroll adjustment is owed (R0.00 delta) "
                "under the active statutory rules."
            ),
        }

    def hitl_pause_node(state: DisputeGraphState) -> dict[str, Any]:
        ext = state.get("extraction") or {}
        emp_id = str(ext["employee_id"])
        calc_id = str(state["engine_calc_id"])
        ver = int(state["erp_record_version"] or 1)
        det_checkpoint_id = state.get("approval_checkpoint_id") or str(
            uuid.uuid5(uuid.NAMESPACE_URL, f"{state['run_id']}:{ver}:{calc_id}")
        )

        # Idempotent insert so LangGraph re-executing this node on resume never duplicates rows.
        deps.hitl_store.create_approval(
            checkpoint_id=det_checkpoint_id,
            run_id=state["run_id"],
            tenant_id=state["tenant_id"],
            employee_id=emp_id,
            erp_record_version=ver,
            adjustment_delta=Decimal(str(state["adjustment_delta"])),
            diff_payload=state.get("diff_payload") or {},
            citations=state.get("citations") or [],
        )
        deps.dispute_store.update_status(state["run_id"], state["tenant_id"], "AWAITING_HITL")

        decision = interrupt(
            {
                "checkpoint_id": det_checkpoint_id,
                "run_id": state["run_id"],
                "tenant_id": state["tenant_id"],
                "employee_id": emp_id,
                "erp_record_version": ver,
                "engine_calc_id": calc_id,
                "adjustment_delta": state["adjustment_delta"],
                "diff_payload": state.get("diff_payload") or {},
                "citations": state.get("citations") or [],
                "status": "AWAITING_HITL",
            }
        )
        return {
            "approval_checkpoint_id": det_checkpoint_id,
            "hitl_decision": decision,
        }

    def route_after_hitl(state: DisputeGraphState) -> str:
        decision = state.get("hitl_decision") or {}
        if decision.get("action") == "approve":
            return "commit"
        return "reject_exit"

    def reject_exit_node(state: DisputeGraphState) -> dict[str, Any]:
        decision = state.get("hitl_decision") or {}
        if state.get("approval_checkpoint_id"):
            deps.hitl_store.update_decision(
                state["approval_checkpoint_id"],
                state["tenant_id"],
                status="REJECTED",
                decision_by=decision.get("manager_id"),
                decision_reason=decision.get("reason", "Rejected by manager"),
            )
        deps.dispute_store.update_status(state["run_id"], state["tenant_id"], "DENIED")
        return {
            "status": "DENIED",
            "denial_code": "HITL_REJECTED",
            "reply": (
                f"Adjustment rejected by manager: {decision.get('reason', 'Shift unverified')}. "
                "Zero ERP writes were made."
            ),
        }

    def commit_node(state: DisputeGraphState) -> dict[str, Any]:
        ext = state.get("extraction") or {}
        emp_id = str(ext["employee_id"])
        decision = state.get("hitl_decision") or {}
        tok = _caller_token(deps, state)

        expected_ver = int(
            decision.get("expected_record_version") or state["erp_record_version"] or 1
        )
        args: dict[str, Any] = {
            "employee_id": emp_id,
            "payslip_id": str(state["payslip_id"]),
            "engine_calc_id": str(state["engine_calc_id"]),
            "adjustment_delta": str(state["adjustment_delta"]),
            "expected_record_version": expected_ver,
            "idempotency_key": f"{state['idempotency_key']}-v{expected_ver}",
            "checkpoint_token": decision.get("checkpoint_token"),
        }
        resp = deps.mcp_proxy.execute_tool("create_payroll_adjustment", args, tok)

        if resp.get("ok"):
            if state.get("approval_checkpoint_id"):
                deps.hitl_store.update_decision(
                    state["approval_checkpoint_id"],
                    state["tenant_id"],
                    status="APPROVED",
                    decision_by=decision.get("manager_id"),
                    decision_reason=decision.get("reason", "Approved by manager"),
                )
            deps.dispute_store.update_status(state["run_id"], state["tenant_id"], "COMMITTED")
            return {
                "status": "COMMITTED",
                "stale_conflict": False,
                "reply": (
                    f"Payroll adjustment of R{state['adjustment_delta']} committed "
                    f"for {emp_id}."
                ),
            }

        error_code = str(resp.get("error_code") or "DENIED")
        if error_code == "STALE_RECORD_CONFLICT":
            if state.get("approval_checkpoint_id"):
                deps.hitl_store.update_decision(
                    state["approval_checkpoint_id"],
                    state["tenant_id"],
                    status="STALE_SUPERSEDED",
                    decision_by=decision.get("manager_id"),
                    decision_reason="ERP record mutated while paused; recomputing diff",
                )
            return {
                "status": "AWAITING_HITL",
                "denial_code": "STALE_RECORD_CONFLICT",
                "stale_conflict": True,
                "force_hitl": True,
                "approval_checkpoint_id": None,
                "hitl_decision": None,
            }

        if error_code in ("BREAKER_TRIPPED", "ERP_EXHAUSTED"):
            deps.mcp_proxy.execute_tool(
                "escalate_to_hr",
                {
                    "category": error_code,
                    "redacted_summary": (
                        f"ERP write degraded ({error_code}) on run {state['run_id']}: "
                        f"{resp.get('message', '')}"
                    ),
                },
                tok,
            )
            deps.dispute_store.update_status(
                state["run_id"], state["tenant_id"], "FAILED_ESCALATED"
            )
            return {
                "status": "FAILED_ESCALATED",
                "denial_code": error_code,
                "escalation_category": error_code,
                "stale_conflict": False,
                "reply": (
                    f"ERP retries exhausted or breaker tripped ({error_code}). "
                    "Escalated to HR for manual completion."
                ),
            }

        deps.dispute_store.update_status(state["run_id"], state["tenant_id"], "DENIED")
        return {
            "status": "DENIED",
            "denial_code": error_code,
            "stale_conflict": False,
            "reply": f"Adjustment blocked at MCP policy proxy ({error_code}).",
        }

    def route_after_commit(state: DisputeGraphState) -> str:
        if state.get("stale_conflict"):
            return "calculate"
        return END

    graph = StateGraph(DisputeGraphState)
    graph.add_node("extract", extract_node)
    graph.add_node("escalate_hr", escalate_hr_node)
    graph.add_node("block_tainted", block_tainted_node)
    graph.add_node("clarify", clarify_node)
    graph.add_node("calculate", calculate_node)
    graph.add_node("no_change_exit", no_change_exit_node)
    graph.add_node("hitl_pause", hitl_pause_node)
    graph.add_node("reject_exit", reject_exit_node)
    graph.add_node("commit", commit_node)

    graph.add_edge(START, "extract")
    graph.add_conditional_edges(
        "extract",
        route_after_extract,
        {
            "escalate_hr": "escalate_hr",
            "block_tainted": "block_tainted",
            "clarify": "clarify",
            "calculate": "calculate",
        },
    )
    graph.add_edge("escalate_hr", END)
    graph.add_edge("block_tainted", END)
    graph.add_edge("clarify", END)
    graph.add_conditional_edges(
        "calculate",
        route_after_calculate,
        {
            "no_change_exit": "no_change_exit",
            "hitl_pause": "hitl_pause",
            "commit": "commit",
            END: END,
        },
    )
    graph.add_edge("no_change_exit", END)
    graph.add_conditional_edges(
        "hitl_pause",
        route_after_hitl,
        {"commit": "commit", "reject_exit": "reject_exit"},
    )
    graph.add_edge("reject_exit", END)
    graph.add_conditional_edges(
        "commit",
        route_after_commit,
        {"calculate": "calculate", END: END},
    )
    return graph.compile(checkpointer=checkpointer)
