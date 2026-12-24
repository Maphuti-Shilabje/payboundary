import json
import random
import time
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import httpx

from mcp_server.policy import ERPConflictError, ERPNotFoundError

_RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class ERPExhaustedError(RuntimeError):
    """Raised when retries against the ERP / chaos proxy are exhausted."""


class ERPBreakerTrippedError(RuntimeError):
    """Raised when pagination or call step cap trips to stop a runaway loop."""


class ResilientHTTPErpClient:
    """HTTP ERPToolClient with idempotent retries, jitter, and pagination breaker."""

    def __init__(
        self,
        base_url: str = "http://chaos_proxy:8002",
        *,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 3,
        base_backoff_s: float = 0.01,
        timeout_s: float = 5.0,
        max_pages: int = 6,
        owner_lookup: Callable[[str], str | None] | None = None,
        chaos_profile: str | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._transport = transport
        self._max_retries = max_retries
        self._base_backoff_s = base_backoff_s
        self._timeout_s = timeout_s
        self._max_pages = max_pages
        self._owner_lookup = owner_lookup
        self._chaos_profile = chaos_profile

    def _sleep(self, attempt: int) -> None:
        if self._base_backoff_s <= 0:
            return
        delay = self._base_backoff_s * (2**attempt) + random.uniform(0, self._base_backoff_s)
        time.sleep(delay)

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str],
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        req_headers = dict(headers)
        if self._chaos_profile:
            req_headers["X-Chaos-Profile"] = self._chaos_profile
        url = f"{self._base_url}{path}"
        last_error: str = "unknown error"

        with httpx.Client(transport=self._transport, timeout=self._timeout_s) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    resp = client.request(
                        method,
                        url,
                        headers=req_headers,
                        params=params,
                        json=json_body,
                    )
                except httpx.TimeoutException as exc:
                    last_error = f"timeout: {exc}"
                    if attempt < self._max_retries:
                        self._sleep(attempt)
                        continue
                    raise ERPExhaustedError(
                        f"ERP request timed out after {attempt + 1} attempts"
                    ) from exc

                if resp.status_code == 404:
                    raise ERPNotFoundError(resp.text)

                if resp.status_code == 409:
                    data = resp.json()
                    raise ERPConflictError(
                        int(data.get("current_record_version", 0)),
                        data.get("current_payslip") or {},
                    )

                if resp.status_code in _RETRYABLE_STATUS:
                    last_error = f"HTTP {resp.status_code}"
                    if attempt < self._max_retries:
                        self._sleep(attempt)
                        continue
                    raise ERPExhaustedError(
                        f"ERP failed with {last_error} after {attempt + 1} attempts"
                    )

                try:
                    parsed = resp.json()
                except json.JSONDecodeError as exc:
                    last_error = f"malformed JSON: {exc}"
                    if attempt < self._max_retries:
                        self._sleep(attempt)
                        continue
                    raise ERPExhaustedError(
                        f"ERP returned malformed JSON after {attempt + 1} attempts"
                    ) from exc

                return resp.status_code, parsed

        raise ERPExhaustedError(f"ERP exhausted: {last_error}")

    def get_employee_owner(self, employee_id: str) -> str | None:
        if self._owner_lookup is not None:
            return self._owner_lookup(employee_id)
        return None

    def get_payslip(self, tenant_id: str, employee_id: str, pay_period: str) -> dict[str, Any]:
        _, data = self._request_json(
            "GET",
            f"/erp/v1/employees/{employee_id}/payslips/{pay_period}",
            headers={"X-Tenant-Id": tenant_id},
        )
        return data

    def get_shifts(
        self,
        tenant_id: str,
        employee_id: str,
        date_from: date,
        date_to: date,
    ) -> list[dict[str, Any]]:
        all_shifts: list[dict[str, Any]] = []
        cursor: str | None = None

        for page in range(1, self._max_pages + 1):
            params = {"from": date_from.isoformat(), "to": date_to.isoformat()}
            if cursor is not None:
                params["cursor"] = cursor
            _, data = self._request_json(
                "GET",
                f"/erp/v1/employees/{employee_id}/shifts",
                headers={"X-Tenant-Id": tenant_id},
                params=params,
            )
            all_shifts.extend(data.get("shifts") or [])
            cursor = data.get("next_cursor")
            if not cursor:
                return all_shifts
            if page >= self._max_pages:
                raise ERPBreakerTrippedError(
                    f"Pagination breaker tripped after {self._max_pages} pages "
                    f"(next_cursor={cursor})"
                )

        return all_shifts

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
    ) -> tuple[int, dict[str, Any]]:
        # Preserve exact Idempotency-Key and If-Match across all retries.
        headers = {
            "X-Tenant-Id": tenant_id,
            "Idempotency-Key": idempotency_key,
            "If-Match": f'"{expected_record_version}"',
        }
        payload = {
            "adjustment_id": adjustment_id,
            "employee_id": employee_id,
            "payslip_id": payslip_id,
            "run_id": run_id,
            "gross_delta": f"{gross_delta:.2f}",
            "paye_delta": f"{paye_delta:.2f}",
            "uif_delta": f"{uif_delta:.2f}",
            "net_delta": f"{net_delta:.2f}",
            "overtime_delta": f"{overtime_delta:.2f}",
            "sunday_holiday_delta": f"{sunday_holiday_delta:.2f}",
            "rule_ids": rule_ids,
            "approved_by": approved_by,
        }
        return self._request_json(
            "POST",
            "/erp/v1/adjustments",
            headers=headers,
            json_body=payload,
        )
