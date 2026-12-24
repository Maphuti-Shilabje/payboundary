"use client";

import { CheckCircle2, Circle, PauseCircle, ShieldX } from "lucide-react";

type StageState = "pass" | "pause" | "deny" | "idle";

interface Stage {
  name: string;
  detail: string;
  state: StageState;
}

function buildStages(status: string, denialCode?: string | null): Stage[] {
  const s = status.toUpperCase();
  if (s === "CLARIFICATION_REQUIRED") {
    return [
      { name: "1. POPIA Intake", detail: "Redacted", state: "pass" },
      { name: "2. Typed Extract", detail: "Missing slot", state: "pause" },
      { name: "3. Hybrid RAG", detail: "Deferred", state: "idle" },
      { name: "4. engine/ Math", detail: "Deferred", state: "idle" },
      { name: "5. MCP & ERP", detail: "0 writes", state: "idle" },
    ];
  }
  if (s === "ESCALATED_HR") {
    return [
      { name: "1. POPIA Intake", detail: "Redacted", state: "pass" },
      { name: "2. Typed Extract", detail: "Out of scope", state: "pause" },
      { name: "3. Hybrid RAG", detail: "Skipped", state: "idle" },
      { name: "4. engine/ Math", detail: "Skipped", state: "idle" },
      { name: "5. MCP & ERP", detail: "HR queue", state: "pause" },
    ];
  }
  if (s === "DENIED") {
    return [
      { name: "1. POPIA Intake", detail: "Redacted", state: "pass" },
      { name: "2. Typed Extract", detail: "Taint flagged", state: "pause" },
      { name: "3. Hybrid RAG", detail: "Isolated", state: "idle" },
      { name: "4. engine/ Math", detail: "Bypass blocked", state: "idle" },
      { name: "5. MCP & ERP", detail: denialCode || "DENY", state: "deny" },
    ];
  }
  if (s === "AWAITING_HITL") {
    return [
      { name: "1. POPIA Intake", detail: "Redacted", state: "pass" },
      { name: "2. Typed Extract", detail: "Valid slots", state: "pass" },
      { name: "3. Hybrid RAG", detail: "Top-5 cited", state: "pass" },
      { name: "4. engine/ Math", detail: "> R2,500 cap", state: "pause" },
      { name: "5. MCP & ERP", detail: "Paused HITL", state: "pause" },
    ];
  }
  if (s === "COMMITTED") {
    return [
      { name: "1. POPIA Intake", detail: "Redacted", state: "pass" },
      { name: "2. Typed Extract", detail: "Valid slots", state: "pass" },
      { name: "3. Hybrid RAG", detail: "Top-5 cited", state: "pass" },
      { name: "4. engine/ Math", detail: "Exact Decimal", state: "pass" },
      { name: "5. MCP & ERP", detail: "Committed", state: "pass" },
    ];
  }
  return [
    { name: "1. POPIA Intake", detail: "Ready", state: "idle" },
    { name: "2. Typed Extract", detail: "Ready", state: "idle" },
    { name: "3. Hybrid RAG", detail: "Ready", state: "idle" },
    { name: "4. engine/ Math", detail: "Ready", state: "idle" },
    { name: "5. MCP & ERP", detail: "Ready", state: "idle" },
  ];
}

export function PipelineRail({
  status,
  denialCode,
}: {
  status: string;
  denialCode?: string | null;
}) {
  const stages = buildStages(status, denialCode);

  return (
    <div className="pipeline-rail" aria-label="Boundary execution pipeline">
      {stages.map((st) => {
        const Icon =
          st.state === "pass"
            ? CheckCircle2
            : st.state === "pause"
              ? PauseCircle
              : st.state === "deny"
                ? ShieldX
                : Circle;
        const iconColor =
          st.state === "pass"
            ? "var(--accent-emerald)"
            : st.state === "pause"
              ? "var(--accent-amber)"
              : st.state === "deny"
                ? "var(--accent-crimson)"
                : "var(--ink-muted)";
        return (
          <div key={st.name} className={`pipeline-step ${st.state}`}>
            <span className="pipeline-step-name">
              <Icon size={13} color={iconColor} aria-hidden="true" />
              {st.name}
            </span>
            <span className="pipeline-step-state">{st.detail}</span>
          </div>
        );
      })}
    </div>
  );
}
