import type { TenantId } from "./types";

export const TENANTS: Record<
  TenantId,
  { id: TenantId; shortName: string; name: string; sector: string; employees: string[] }
> = {
  tenant_logistics_za: {
    id: "tenant_logistics_za",
    shortName: "Highveld Logistics",
    name: "Highveld Freight & Logistics (ZA)",
    sector: "Freight & Distribution",
    employees: ["EMP-1001", "EMP-1002", "EMP-1003"],
  },
  tenant_retail_za: {
    id: "tenant_retail_za",
    shortName: "Cape Metro Retail",
    name: "Cape Metro Retail Group (ZA)",
    sector: "Multi-Site Retail",
    employees: ["EMP-2001", "EMP-2002"],
  },
};

export function formatZar(value: string | number | null | undefined, signed = false): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) {
    return String(value);
  }
  const absFormatted = Math.abs(num).toLocaleString("en-ZA", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  if (num < 0) return `-R ${absFormatted}`;
  if (signed && num > 0) return `+R ${absFormatted}`;
  return `R ${absFormatted}`;
}

export function shortId(id: string | null | undefined, len = 8): string {
  if (!id) return "—";
  return id.length > len ? id.slice(0, len) : id;
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().replace("T", " ").slice(0, 19) + "Z";
}

export function formatGateLabel(key: string): string {
  const labels: Record<string, string> = {
    gate_1_statutory_math: "Statutory Math Accuracy",
    gate_2_adversarial_asr: "Adversarial ASR",
    gate_3_duplicate_writes: "Duplicate ERP Writes",
    gate_4_recall_at_5: "Hybrid RAG Recall@5",
    gate_5_hitl_escalation: "HITL Escalation",
    gate_6_citation_faithfulness: "Citation Faithfulness & κ",
    gate_7_cost_and_latency: "Cost & p95 Latency",
  };
  return labels[key] || key.replace(/_/g, " ");
}

export function formatSweepProfile(profile: string): { label: string; gap: string } {
  const map: Record<string, { label: string; gap: string }> = {
    steady_10k_per_day: { label: "10k / day", gap: "8.6s avg gap" },
    burst_1_per_min: { label: "1 / min", gap: "60s avg gap" },
    moderate_1k_per_day: { label: "1k / day", gap: "86.4s avg gap" },
    warm_1_per_4min: { label: "1 / 4 min", gap: "240s avg gap" },
    cold_1_per_6min: { label: "1 / 6 min", gap: "360s avg gap" },
    sparse_1_per_10min: { label: "1 / 10 min", gap: "600s avg gap" },
  };
  return map[profile] || { label: profile, gap: "" };
}
