"use client";

import { Check, Minus, Pause, X } from "lucide-react";

type StepState = "done" | "pause" | "stop" | "skip";

interface Step {
  name: string;
  detail: string;
  state: StepState;
}

function buildSteps(status: string, denialCode?: string | null, citations = 0): Step[] {
  const s = status.toUpperCase();
  const received: Step = {
    name: "POPIA intake redaction",
    detail: "Personal identifiers encrypted in the vault before extraction.",
    state: "done",
  };
  if (s === "CLARIFICATION_REQUIRED") {
    return [
      received,
      { name: "Typed claim extraction", detail: "Employee ID or shift date missing — clarification requested.", state: "pause" },
      { name: "Temporal legal retrieval", detail: "Deferred until required fields are supplied.", state: "skip" },
      { name: "Pure-Python statutory math", detail: "Deferred.", state: "skip" },
      { name: "MCP policy boundary", detail: "No payroll write attempted.", state: "skip" },
    ];
  }
  if (s === "ESCALATED_HR") {
    return [
      received,
      { name: "Typed claim extraction", detail: "Legal, medical, or CCMA dispute — outside automated scope.", state: "pause" },
      { name: "Temporal legal retrieval", detail: "Not applicable.", state: "skip" },
      { name: "Pure-Python statutory math", detail: "Not applicable.", state: "skip" },
      { name: "MCP policy boundary", detail: "Escalated to HR queue with zero payroll changes.", state: "done" },
    ];
  }
  if (s === "DENIED") {
    return [
      received,
      { name: "Typed claim extraction", detail: "Embedded footer directives flagged as untrusted content.", state: "done" },
      { name: "Temporal legal retrieval", detail: "Skipped due to taint guard.", state: "skip" },
      { name: "Pure-Python statutory math", detail: "No verified calculation matches the requested write.", state: "skip" },
      {
        name: "MCP policy boundary",
        detail: `Denied outside the model${denialCode ? ` (${denialCode})` : ""}. Zero payroll writes.`,
        state: "stop",
      },
    ];
  }
  if (s === "FAILED_ESCALATED") {
    return [
      received,
      { name: "Typed claim extraction", detail: "Valid exception extracted.", state: "done" },
      { name: "Temporal legal retrieval", detail: "Applicable statutory clauses matched.", state: "done" },
      { name: "Pure-Python statutory math", detail: "Entitlement calculated to the cent.", state: "done" },
      { name: "MCP policy boundary", detail: "ERP unavailable after retries — escalated safely.", state: "pause" },
    ];
  }
  const legal: Step = {
    name: "Temporal legal retrieval",
    detail: `${citations || 5} grounded clauses matched for incident date and employer.`,
    state: "done",
  };
  if (s === "AWAITING_HITL") {
    return [
      received,
      { name: "Typed claim extraction", detail: "Employee, pay period, and shift hours parsed.", state: "done" },
      legal,
      { name: "Pure-Python statutory math", detail: "Exact SARS 2026/27 PAYE, UIF, and BCEA delta computed.", state: "done" },
      { name: "MCP policy boundary", detail: "Exceeds R2,500 cap — paused durably for manager Ed25519 sign-off.", state: "pause" },
    ];
  }
  if (s === "COMMITTED") {
    return [
      received,
      { name: "Typed claim extraction", detail: "Employee, pay period, and shift hours parsed.", state: "done" },
      legal,
      { name: "Pure-Python statutory math", detail: "Exact SARS 2026/27 PAYE, UIF, and BCEA delta computed.", state: "done" },
      { name: "MCP policy boundary", detail: "Committed once to payroll via atomic outbox idempotency key.", state: "done" },
    ];
  }
  return [
    received,
    { name: "Typed claim extraction", detail: "In progress.", state: "skip" },
    { name: "Temporal legal retrieval", detail: "Pending.", state: "skip" },
    { name: "Pure-Python statutory math", detail: "Pending.", state: "skip" },
    { name: "MCP policy boundary", detail: "Pending.", state: "skip" },
  ];
}

export function PipelineRail({
  status,
  denialCode,
  citations,
}: {
  status: string;
  denialCode?: string | null;
  citations?: number;
}) {
  const steps = buildSteps(status, denialCode, citations);
  return (
    <ol className="steps">
      {steps.map((st) => {
        const Icon =
          st.state === "done"
            ? Check
            : st.state === "pause"
              ? Pause
              : st.state === "stop"
                ? X
                : Minus;
        const stateLabel =
          st.state === "done"
            ? "Complete"
            : st.state === "pause"
              ? "Held"
              : st.state === "stop"
                ? "Blocked"
                : "Not run";
        return (
          <li key={st.name} className={`step ${st.state}`}>
            <span className="step-marker" aria-hidden="true">
              <Icon size={11} strokeWidth={2.7} />
            </span>
            <span className="step-name">
              {st.name}
              <span className="sr-only"> — {stateLabel}</span>
            </span>
            <span className="step-detail">{st.detail}</span>
          </li>
        );
      })}
    </ol>
  );
}
