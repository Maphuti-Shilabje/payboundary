import type {
  AblationReport,
  ApproveResponse,
  DemoTokenResponse,
  HealthResponse,
  HITLApproval,
  RejectResponse,
  ReplayResponse,
  ScenarioId,
  SimulatorResponse,
  StaleConflictResponse,
  TenantId,
  TraceDetail,
  TraceSummary,
} from "./types";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "/backend";

export class ApiError<T = unknown> extends Error {
  status: number;
  body: T;

  constructor(status: number, message: string, body: T) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  let resp: Response;
  try {
    resp = await fetch(url, {
      ...init,
      cache: "no-store",
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Network error";
    throw new ApiError(0, `API unreachable at ${API_BASE_URL} (${msg})`, null);
  }

  const contentType = resp.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await resp.json() : await resp.text();

  if (!resp.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? String((payload as { detail: unknown }).detail)
        : payload && typeof payload === "object" && "message" in payload
          ? String((payload as { message: unknown }).message)
          : `HTTP ${resp.status}`;
    throw new ApiError(resp.status, detail, payload);
  }

  return payload as T;
}

export async function checkHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/health");
}

export async function mintDemoToken(tenantId: TenantId): Promise<DemoTokenResponse> {
  return request<DemoTokenResponse>("/api/v1/auth/demo-token", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tenant_id: tenantId }),
  });
}

export async function submitDispute(params: {
  tenantId: TenantId;
  employeeId?: string;
  messageText: string;
  file?: File | null;
}): Promise<SimulatorResponse> {
  const form = new FormData();
  form.append("tenant_id", params.tenantId);
  if (params.employeeId?.trim()) {
    form.append("employee_id", params.employeeId.trim());
  }
  form.append("message_text", params.messageText);
  if (params.file) {
    form.append("file", params.file);
  }
  return request<SimulatorResponse>("/api/v1/simulator/disputes", {
    method: "POST",
    body: form,
  });
}

export async function runScenario(scenarioId: ScenarioId): Promise<SimulatorResponse> {
  return request<SimulatorResponse>(`/api/v1/simulator/scenarios/${scenarioId}`, {
    method: "POST",
  });
}

export async function listHitlApprovals(
  token: string,
  status: string | null = "PENDING",
): Promise<{ tenant_id: string; approvals: HITLApproval[] }> {
  const effectiveStatus = status === null || status.toUpperCase() === "ALL" ? "ALL" : status;
  return request<{ tenant_id: string; approvals: HITLApproval[] }>(
    `/api/v1/hitl/approvals?status=${encodeURIComponent(effectiveStatus)}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    },
  );
}

export async function approveCheckpoint(
  token: string,
  checkpointId: string,
  expectedRecordVersion: number,
  reason: string,
): Promise<{ kind: "approved"; data: ApproveResponse } | { kind: "conflict"; data: StaleConflictResponse }> {
  try {
    const data = await request<ApproveResponse>(
      `/api/v1/hitl/approvals/${checkpointId}/approve`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          expected_record_version: expectedRecordVersion,
          reason,
        }),
      },
    );
    return { kind: "approved", data };
  } catch (err) {
    if (err instanceof ApiError && err.status === 409 && err.body && typeof err.body === "object") {
      const b = err.body as StaleConflictResponse;
      if (b.status === "STALE_SUPERSEDED") {
        return { kind: "conflict", data: b };
      }
    }
    throw err;
  }
}

export async function rejectCheckpoint(
  token: string,
  checkpointId: string,
  reason: string,
): Promise<RejectResponse> {
  return request<RejectResponse>(`/api/v1/hitl/approvals/${checkpointId}/reject`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ reason }),
  });
}

export async function mutateErpRecord(
  tenantId: string,
  employeeId: string,
  payPeriod = "2026-11",
): Promise<{ tenant_id: string; employee_id: string; payslip_id: string; record_version: number }> {
  return request("/api/v1/simulator/mutate-erp", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tenant_id: tenantId, employee_id: employeeId, pay_period: payPeriod }),
  });
}

export async function resetDemoPayslips(): Promise<{
  status: string;
  payslips_reset: string[];
  audit_log_preserved: boolean;
}> {
  return request("/api/v1/simulator/reset-demo", {
    method: "POST",
  });
}

export async function listTraces(tenantId?: string, limit = 30): Promise<{ traces: TraceSummary[] }> {
  const params = new URLSearchParams({ limit: String(limit) });
  if (tenantId) {
    params.set("tenant_id", tenantId);
  }
  return request<{ traces: TraceSummary[] }>(`/api/v1/traces?${params.toString()}`);
}

export async function getTraceDetail(runId: string): Promise<TraceDetail> {
  return request<TraceDetail>(`/api/v1/traces/${runId}`);
}

export async function replayTrace(runId: string): Promise<ReplayResponse> {
  return request<ReplayResponse>(`/api/v1/traces/${runId}/replay`, {
    method: "POST",
  });
}

export async function getAblationReport(): Promise<AblationReport> {
  return request<AblationReport>("/api/v1/costs/ablations");
}
