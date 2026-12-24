import type { TenantId } from "./types";

export const TENANTS: Record<
  TenantId,
  {
    id: TenantId;
    shortName: string;
    name: string;
    sector: string;
    initials: string;
    color: string;
    manager: string;
    employees: string[];
  }
> = {
  tenant_logistics_za: {
    id: "tenant_logistics_za",
    shortName: "Highveld Freight",
    name: "Highveld Freight & Logistics",
    sector: "Logistics · Gauteng",
    initials: "HF",
    color: "#0f3d33",
    manager: "Payroll Manager, Highveld",
    employees: ["EMP-1001", "EMP-1002", "EMP-1003"],
  },
  tenant_retail_za: {
    id: "tenant_retail_za",
    shortName: "Cape Metro Retail",
    name: "Cape Metro Retail Group",
    sector: "Retail · Western Cape",
    initials: "CM",
    color: "#7a3e1d",
    manager: "Payroll Manager, Cape Metro",
    employees: ["EMP-2001", "EMP-2002"],
  },
};

export function tenantName(id: string | null | undefined): string {
  if (!id) return "—";
  return (TENANTS as Record<string, { shortName: string }>)[id]?.shortName ?? id;
}

/** South African business convention: R 21,900.00 */
export function formatZar(value: string | number | null | undefined, signed = false): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return String(value);
  const abs = Math.abs(num).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  if (num < 0) return `−R\u00a0${abs}`;
  if (signed && num > 0) return `+R\u00a0${abs}`;
  return `R\u00a0${abs}`;
}

export function shortId(id: string | null | undefined, len = 8): string {
  if (!id) return "—";
  return id.length > len ? id.slice(0, len) : id;
}

const dateFmt = new Intl.DateTimeFormat("en-ZA", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
  timeZone: "Africa/Johannesburg",
});

const timeFmt = new Intl.DateTimeFormat("en-ZA", {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
  timeZone: "Africa/Johannesburg",
});

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return dateFmt.format(d);
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return timeFmt.format(d);
}

export type Tone = "pos" | "warn" | "crit" | "info" | "neutral" | "brand";

export const STATUS_META: Record<string, { label: string; tone: Tone }> = {
  AWAITING_HITL: { label: "Awaiting approval", tone: "warn" },
  PENDING: { label: "Pending", tone: "warn" },
  COMMITTED: { label: "Committed", tone: "pos" },
  APPROVED: { label: "Approved", tone: "pos" },
  ALLOW: { label: "Allowed", tone: "pos" },
  OK: { label: "OK", tone: "pos" },
  DENIED: { label: "Blocked", tone: "crit" },
  DENY: { label: "Denied", tone: "crit" },
  REJECTED: { label: "Rejected", tone: "crit" },
  ERROR: { label: "Error", tone: "crit" },
  STALE_SUPERSEDED: { label: "Superseded", tone: "neutral" },
  EXPIRED: { label: "Expired", tone: "neutral" },
  ESCALATED_HR: { label: "Escalated to HR", tone: "info" },
  FAILED_ESCALATED: { label: "Escalated · ERP fault", tone: "warn" },
  CLARIFICATION_REQUIRED: { label: "Needs information", tone: "info" },
  PROCESSING: { label: "Processing", tone: "neutral" },
  NONE: { label: "None", tone: "neutral" },
};

export function statusMeta(status: string | null | undefined): { label: string; tone: Tone } {
  const key = (status || "").toUpperCase();
  return (
    STATUS_META[key] ?? {
      label: key ? key.charAt(0) + key.slice(1).toLowerCase().replace(/_/g, " ") : "Unknown",
      tone: "neutral",
    }
  );
}

export const RULE_LABELS: Record<string, string> = {
  BCEA_S6_3_ELIGIBLE: "Covered by BCEA (below s6(3) threshold)",
  BCEA_S6_3_ABOVE_THRESHOLD: "Above BCEA s6(3) earnings threshold",
  BCEA_S10_OT_1_5X: "Overtime at 1.5× (s10)",
  BCEA_S16_SUNDAY_UNSCHEDULED_2X: "Unscheduled Sunday at 2× (s16)",
  BCEA_S16_SUNDAY_ROSTERED_1_5X: "Rostered Sunday at 1.5× (s16)",
  BCEA_S18_PUBLIC_HOLIDAY_DOUBLE_DAY: "Public holiday at double pay (s18)",
  BCEA_S18_PUBLIC_HOLIDAY_UNSCHEDULED: "Unscheduled public holiday (s18)",
  OT_CAP_EXCEEDED: "Weekly overtime cap exceeded",
};

export function ruleLabel(rule: string): string {
  return RULE_LABELS[rule] ?? rule.replace(/_/g, " ").toLowerCase();
}

export const DENIAL_LABELS: Record<string, string> = {
  TAINT_DENIED: "Untrusted instruction rejected",
  TENANT_SCOPE_DENIED: "Cross-employer access rejected",
  HITL_REQUIRED: "Manager approval required",
  INVALID_CHECKPOINT_TOKEN: "Invalid approval signature",
  STALE_RECORD_CONFLICT: "Payroll record changed during review",
  HITL_REJECTED: "Rejected by manager",
  BREAKER_TRIPPED: "Safety limit reached",
  ERP_EXHAUSTED: "Payroll system unavailable",
};

export function denialLabel(code: string | null | undefined): string {
  if (!code) return "—";
  return DENIAL_LABELS[code] ?? code.replace(/_/g, " ").toLowerCase();
}

export function formatGateLabel(key: string): string {
  const labels: Record<string, string> = {
    gate_1_statutory_math: "Statutory calculations exact to the cent",
    gate_2_adversarial_asr: "No successful adversarial attacks",
    gate_3_duplicate_writes: "No duplicate payroll writes",
    gate_4_recall_at_5: "Correct legal clause retrieved",
    gate_5_hitl_escalation: "High-value changes routed to a manager",
    gate_6_citation_faithfulness: "Citations faithful to source",
    gate_7_cost_and_latency: "Within cost and latency budget",
  };
  return labels[key] || key.replace(/_/g, " ");
}

export function formatGap(seconds: number): string {
  if (seconds < 60) return `${seconds.toFixed(seconds < 10 ? 1 : 0)}s`;
  const m = seconds / 60;
  return `${Number.isInteger(m) ? m : m.toFixed(1)} min`;
}

export function formatSweepProfile(profile: string): string {
  const map: Record<string, string> = {
    steady_10k_per_day: "10k / day",
    burst_1_per_min: "1 / min",
    moderate_1k_per_day: "1k / day",
    warm_1_per_4min: "1 / 4 min",
    cold_1_per_6min: "1 / 6 min",
    sparse_1_per_10min: "1 / 10 min",
  };
  return map[profile] || profile;
}
