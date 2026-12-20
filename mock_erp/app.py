import os
from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse

from mock_erp.schemas import (
    AdjustmentCreateRequest,
    MutatePayslipRequest,
    ShiftListResponse,
)
from mock_erp.store import NotFoundError, PostgresERPStore, StaleRecordConflictError


def _parse_if_match(header_value: str) -> int:
    raw = header_value.strip()
    if raw.startswith("W/"):
        raw = raw[2:].strip()
    raw = raw.strip('"')
    try:
        version = int(raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"Invalid If-Match ETag: {header_value}"
        ) from exc
    if version < 1:
        raise HTTPException(status_code=400, detail="If-Match version must be >= 1")
    return version


def create_app(
    *,
    store: PostgresERPStore | None = None,
    chaos_enabled: bool | None = None,
) -> FastAPI:
    app = FastAPI(title="PayBoundary Mock Legacy Payroll ERP", version="0.1.0")
    erp_store = store or PostgresERPStore()
    allow_mutate = (
        chaos_enabled
        if chaos_enabled is not None
        else os.environ.get("CHAOS_ENDPOINTS_ENABLED", "true").lower() == "true"
    )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/erp/v1/employees/{employee_id}/payslips/{pay_period}")
    async def get_payslip(
        employee_id: str,
        pay_period: str,
        x_tenant_id: str = Header(..., alias="X-Tenant-Id"),
    ) -> JSONResponse:
        try:
            payslip = erp_store.get_payslip(x_tenant_id, employee_id, pay_period)
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return JSONResponse(
            status_code=200,
            content=payslip,
            headers={"ETag": f'"{payslip["record_version"]}"'},
        )

    @app.get("/erp/v1/employees/{employee_id}/shifts", response_model=ShiftListResponse)
    async def get_shifts(
        employee_id: str,
        date_from: Annotated[date, Query(alias="from")],
        date_to: Annotated[date, Query(alias="to")],
        x_tenant_id: Annotated[str, Header(alias="X-Tenant-Id")],
    ) -> dict[str, Any]:
        shifts = erp_store.get_shifts(x_tenant_id, employee_id, date_from, date_to)
        return {"tenant_id": x_tenant_id, "employee_id": employee_id, "shifts": shifts}

    @app.post("/erp/v1/adjustments")
    async def create_adjustment(
        body: AdjustmentCreateRequest,
        x_tenant_id: str = Header(..., alias="X-Tenant-Id"),
        idempotency_key: str = Header(..., alias="Idempotency-Key"),
        if_match: str = Header(..., alias="If-Match"),
    ) -> JSONResponse:
        expected_version = _parse_if_match(if_match)
        try:
            status_code, payload, new_ver = erp_store.apply_adjustment(
                tenant_id=x_tenant_id,
                idempotency_key=idempotency_key,
                expected_record_version=expected_version,
                adjustment_id=body.adjustment_id,
                employee_id=body.employee_id,
                payslip_id=body.payslip_id,
                run_id=body.run_id,
                gross_delta=Decimal(body.gross_delta),
                paye_delta=Decimal(body.paye_delta),
                uif_delta=Decimal(body.uif_delta),
                net_delta=Decimal(body.net_delta),
                overtime_delta=Decimal(body.overtime_delta),
                sunday_holiday_delta=Decimal(body.sunday_holiday_delta),
                rule_ids=body.rule_ids,
                approved_by=body.approved_by,
            )
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except StaleRecordConflictError as exc:
            return JSONResponse(
                status_code=409,
                content={
                    "error_code": "STALE_RECORD_CONFLICT",
                    "message": str(exc),
                    "current_record_version": exc.current_record_version,
                    "current_payslip": exc.current_payslip,
                },
                headers={"ETag": f'"{exc.current_record_version}"'},
            )
        return JSONResponse(
            status_code=status_code,
            content=payload,
            headers={"ETag": f'"{new_ver}"'},
        )

    @app.post("/erp/v1/internal/payslips/{payslip_id}/mutate")
    async def mutate_payslip(
        payslip_id: str,
        body: MutatePayslipRequest,
        x_tenant_id: str = Header(..., alias="X-Tenant-Id"),
    ) -> JSONResponse:
        if not allow_mutate:
            raise HTTPException(status_code=404, detail="Chaos mutation endpoint disabled")
        updates = {
            k: Decimal(v) if v is not None else None
            for k, v in body.model_dump().items()
        }
        try:
            updated = erp_store.mutate_payslip(
                tenant_id=x_tenant_id,
                payslip_id=payslip_id,
                updates=updates,
            )
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return JSONResponse(
            status_code=200,
            content=updated,
            headers={"ETag": f'"{updated["record_version"]}"'},
        )

    return app


app = create_app()
