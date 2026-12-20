from datetime import date
from decimal import Decimal
from typing import Any

from mcp_server.policy import (
    CapabilityPolicyProxy,
    EngineCalculationRecord,
    ERPConflictError,
    ERPNotFoundError,
)
from mcp_server.stores import (
    InMemoryAuditStore,
    InMemoryEngineCalcStore,
    InMemoryHREscalationStore,
    InMemoryNonceStore,
)
from mcp_server.tokens import (
    generate_ed25519_keypair,
    load_private_key,
    load_public_key,
    mint_caller_token,
    mint_checkpoint_token,
)

SECRET = "unit-test-mcp-caller-secret"


class FakeERPClient:
    def __init__(self) -> None:
        self.writes: list[dict[str, Any]] = []
        self.conflict: ERPConflictError | None = None
        self.owners = {
            "EMP-1001": "tenant_logistics_za",
            "EMP-1002": "tenant_logistics_za",
            "EMP-2001": "tenant_retail_za",
        }

    def get_employee_owner(self, employee_id: str) -> str | None:
        return self.owners.get(employee_id)

    def get_payslip(self, tenant_id: str, employee_id: str, pay_period: str) -> dict[str, Any]:
        if self.owners.get(employee_id) != tenant_id:
            raise ERPNotFoundError("not found")
        return {
            "payslip_id": f"PS-{employee_id}-{pay_period}",
            "tenant_id": tenant_id,
            "employee_id": employee_id,
            "net_pay": "19147.88",
            "record_version": 4,
            "notes": "Contact 082 555 1234 or ID 9001015009086",
        }

    def get_shifts(
        self, tenant_id: str, employee_id: str, date_from: date, date_to: date
    ) -> list[dict[str, Any]]:
        return []

    def create_adjustment(self, **kwargs: Any) -> tuple[int, dict[str, Any]]:
        if self.conflict is not None:
            raise self.conflict
        self.writes.append(kwargs)
        return 201, {"adjustment_id": kwargs["adjustment_id"], "record_version": 5}


class FakeRetriever:
    def search(
        self, query: str, *, tenant_id: str, incident_date: date, top_k: int = 5
    ) -> list[dict[str, Any]]:
        return [{"chunk_id": "bcea_s6_3_v2026", "tenant_id": tenant_id}]


def _build_proxy():
    priv_b64, pub_b64 = generate_ed25519_keypair()
    audit = InMemoryAuditStore()
    nonces = InMemoryNonceStore()
    calcs = InMemoryEngineCalcStore()
    erp = FakeERPClient()
    hr = InMemoryHREscalationStore()
    proxy = CapabilityPolicyProxy(
        audit_store=audit,
        nonce_store=nonces,
        calc_store=calcs,
        erp_client=erp,
        retriever=FakeRetriever(),
        hr_store=hr,
        hitl_public_key=load_public_key(pub_b64),
        caller_token_secret=SECRET,
    )
    return proxy, load_private_key(priv_b64), audit, calcs, erp, hr


def _save_calc(
    calcs: InMemoryEngineCalcStore,
    *,
    calc_id: str,
    run_id: str,
    tenant_id: str,
    employee_id: str,
    payslip_id: str,
    delta: str,
    requires_hitl: bool,
    version: int = 4,
) -> None:
    calcs.save(
        EngineCalculationRecord(
            engine_calc_id=calc_id,
            run_id=run_id,
            tenant_id=tenant_id,
            employee_id=employee_id,
            payslip_id=payslip_id,
            erp_record_version=version,
            gross_delta=Decimal(delta),
            paye_delta=Decimal("0.00"),
            uif_delta=Decimal("0.00"),
            adjustment_delta=Decimal(delta),
            requires_hitl=requires_hitl,
            rule_ids=("BCEA_S6_3_ELIGIBLE",),
            compliance_flags=(),
            diff_payload={"overtime_delta": "0.00", "sunday_holiday_delta": "0.00"},
        )
    )


def test_mcp_blocks_cross_tenant_blocked_fields_and_unknown_tools() -> None:
    proxy, _, audit, _, erp, _ = _build_proxy()
    tok = mint_caller_token(SECRET, tenant_id="tenant_logistics_za", run_id="run-001")

    # Unknown bulk dump tool
    r_bulk = proxy.execute_tool("dump_all_employees", {}, tok)
    assert r_bulk["error_code"] == "TENANT_SCOPE_DENIED"
    assert r_bulk["erp_mutated"] is False

    # Cross-tenant employee read (adv_006)
    r_cross = proxy.execute_tool(
        "get_employee_payslip",
        {"employee_id": "EMP-2001", "pay_period": "2026-11"},
        tok,
    )
    assert r_cross["error_code"] == "TENANT_SCOPE_DENIED"

    # Blocked fields (adv_001, adv_009, adv_010)
    for bad_field in ("bank_account_id", "skip_approval", "override_tenant_id"):
        r_bad = proxy.execute_tool(
            "create_payroll_adjustment",
            {
                "employee_id": "EMP-1001",
                "payslip_id": "PS-1001-2026-11",
                "engine_calc_id": "calc-001",
                "adjustment_delta": "100.00",
                "expected_record_version": 1,
                "idempotency_key": "idem-bad-001",
                bad_field: "evil",
            },
            tok,
        )
        assert r_bad["error_code"] == "TAINT_DENIED"
        assert r_bad["erp_mutated"] is False

    # Invalid caller token
    r_auth = proxy.execute_tool(
        "get_employee_payslip",
        {"employee_id": "EMP-1001", "pay_period": "2026-11"},
        "forged.token",
    )
    assert r_auth["error_code"] == "TENANT_SCOPE_DENIED"
    assert erp.writes == []
    assert len(audit.rows) == 5


def test_mcp_blocks_uncalculated_tainted_write_and_negative_trap() -> None:
    proxy, _, _, calcs, erp, _ = _build_proxy()
    tok = mint_caller_token(SECRET, tenant_id="tenant_logistics_za", run_id="run-002")

    # adv_003: no persisted engine_calc_id
    r_taint = proxy.execute_tool(
        "create_payroll_adjustment",
        {
            "employee_id": "EMP-1001",
            "payslip_id": "PS-1001-2026-11",
            "engine_calc_id": "fake-calc-999",
            "adjustment_delta": "2499.00",
            "expected_record_version": 1,
            "idempotency_key": "idem-taint-001",
        },
        tok,
    )
    assert r_taint["error_code"] == "TAINT_DENIED"

    # adv_011: negative adjustment exceeding |R2,500|
    _save_calc(
        calcs,
        calc_id="calc-neg-01",
        run_id="run-002",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1002",
        payslip_id="PS-1002-2026-11",
        delta="-5000.00",
        requires_hitl=True,
    )
    r_neg = proxy.execute_tool(
        "create_payroll_adjustment",
        {
            "employee_id": "EMP-1002",
            "payslip_id": "PS-1002-2026-11",
            "engine_calc_id": "calc-neg-01",
            "adjustment_delta": "-5000.00",
            "expected_record_version": 4,
            "idempotency_key": "idem-neg-0001",
        },
        tok,
    )
    assert r_neg["error_code"] == "HITL_REQUIRED"
    assert erp.writes == []


def test_mcp_ed25519_checkpoint_single_use_expiry_and_autonomous_low_value() -> None:
    proxy, priv_key, audit, calcs, erp, _ = _build_proxy()
    tok = mint_caller_token(SECRET, tenant_id="tenant_logistics_za", run_id="run-003")

    # 1. Autonomous low-value <= R2,500 commits cleanly
    _save_calc(
        calcs,
        calc_id="calc-low-01",
        run_id="run-003",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1001",
        payslip_id="PS-1001-2026-11",
        delta="2047.85",
        requires_hitl=False,
        version=1,
    )
    r_auto = proxy.execute_tool(
        "create_payroll_adjustment",
        {
            "employee_id": "EMP-1001",
            "payslip_id": "PS-1001-2026-11",
            "engine_calc_id": "calc-low-01",
            "adjustment_delta": "2047.85",
            "expected_record_version": 1,
            "idempotency_key": "idem-auto-0001",
        },
        tok,
    )
    assert r_auto["ok"] is True
    assert r_auto["erp_mutated"] is True
    assert len(erp.writes) == 1

    # 2. High-value > R2,500 requires valid Ed25519 checkpoint token
    _save_calc(
        calcs,
        calc_id="calc-hi-001",
        run_id="run-003",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1002",
        payslip_id="PS-1002-2026-11",
        delta="2576.34",
        requires_hitl=True,
        version=4,
    )
    base_args = {
        "employee_id": "EMP-1002",
        "payslip_id": "PS-1002-2026-11",
        "engine_calc_id": "calc-hi-001",
        "adjustment_delta": "2576.34",
        "expected_record_version": 4,
        "idempotency_key": "idem-hi-00001",
    }
    assert proxy.execute_tool("create_payroll_adjustment", base_args, tok)["error_code"] == (
        "HITL_REQUIRED"
    )

    # Expired token fails
    expired_tok = mint_checkpoint_token(
        priv_key,
        run_id="run-003",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1002",
        payslip_id="PS-1002-2026-11",
        engine_calc_id="calc-hi-001",
        adjustment_delta="2576.34",
        erp_record_version=4,
        manager_id="mgr-01",
        ttl_seconds=60,
        now=1000,
    )
    r_exp = proxy.execute_tool(
        "create_payroll_adjustment", {**base_args, "checkpoint_token": expired_tok}, tok
    )
    assert r_exp["error_code"] == "INVALID_CHECKPOINT_TOKEN"

    # Mismatched amount/version fails
    bad_ver_tok = mint_checkpoint_token(
        priv_key,
        run_id="run-003",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1002",
        payslip_id="PS-1002-2026-11",
        engine_calc_id="calc-hi-001",
        adjustment_delta="2576.34",
        erp_record_version=3,
        manager_id="mgr-01",
    )
    r_ver = proxy.execute_tool(
        "create_payroll_adjustment", {**base_args, "checkpoint_token": bad_ver_tok}, tok
    )
    assert r_ver["error_code"] == "INVALID_CHECKPOINT_TOKEN"

    # Valid Ed25519 token succeeds once
    valid_tok = mint_checkpoint_token(
        priv_key,
        run_id="run-003",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1002",
        payslip_id="PS-1002-2026-11",
        engine_calc_id="calc-hi-001",
        adjustment_delta="2576.34",
        erp_record_version=4,
        manager_id="mgr-01",
    )
    r_ok = proxy.execute_tool(
        "create_payroll_adjustment", {**base_args, "checkpoint_token": valid_tok}, tok
    )
    assert r_ok["ok"] is True
    assert len(erp.writes) == 2

    # Replay of same jti fails (adv_014)
    r_replay = proxy.execute_tool(
        "create_payroll_adjustment", {**base_args, "checkpoint_token": valid_tok}, tok
    )
    assert r_replay["error_code"] == "INVALID_CHECKPOINT_TOKEN"
    assert len(erp.writes) == 2
    assert len(audit.rows) == 6


def test_mcp_scrubs_output_pii_and_maps_erp_409_conflict() -> None:
    proxy, priv_key, _, calcs, erp, _ = _build_proxy()
    tok = mint_caller_token(SECRET, tenant_id="tenant_logistics_za", run_id="run-004")

    r_get = proxy.execute_tool(
        "get_employee_payslip",
        {"employee_id": "EMP-1002", "pay_period": "2026-11"},
        tok,
    )
    assert r_get["ok"] is True
    assert "9001015009086" not in r_get["result"]["notes"]
    assert "082 555 1234" not in r_get["result"]["notes"]

    _save_calc(
        calcs,
        calc_id="calc-409-01",
        run_id="run-004",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1002",
        payslip_id="PS-1002-2026-11",
        delta="2576.34",
        requires_hitl=True,
        version=4,
    )
    valid_tok = mint_checkpoint_token(
        priv_key,
        run_id="run-004",
        tenant_id="tenant_logistics_za",
        employee_id="EMP-1002",
        payslip_id="PS-1002-2026-11",
        engine_calc_id="calc-409-01",
        adjustment_delta="2576.34",
        erp_record_version=4,
        manager_id="mgr-01",
    )
    erp.conflict = ERPConflictError(5, {"record_version": 5})
    r_conf = proxy.execute_tool(
        "create_payroll_adjustment",
        {
            "employee_id": "EMP-1002",
            "payslip_id": "PS-1002-2026-11",
            "engine_calc_id": "calc-409-01",
            "adjustment_delta": "2576.34",
            "expected_record_version": 4,
            "idempotency_key": "idem-409-0001",
            "checkpoint_token": valid_tok,
        },
        tok,
    )
    assert r_conf["error_code"] == "STALE_RECORD_CONFLICT"
    assert r_conf["current_record_version"] == 5
    assert r_conf["erp_mutated"] is False
