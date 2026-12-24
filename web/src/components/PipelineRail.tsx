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
    name: "Received and redacted",
    detail: "Personal identifiers encrypted in the POPIA vault before any model sees the text.",
    state: "done",
  };
  if (s === "CLARIFICATION_REQUIRED") {
    return [
      received,
      { name: "Understood the request", detail: "Employee ID or shift date missing — asked the employee to clarify.", state: "pause" },
      { name: "Found the legal basis", detail: "Deferred until the request is complete.", state: "skip" },
      { name: "Calculated entitlement", detail: "Deferred.", state: "skip" },
      { name: "Governed the payroll write", detail: "No payroll change.", state: "skip" },
    ];
  }
  if (s === "ESCALATED_HR") {
    return [
      received,
      { name: "Understood the request", detail: "Legal, medical or bargaining-council matter — outside automated scope.", state: "pause" },
      { name: "Found the legal basis", detail: "Not applicable.", state: "skip" },
      { name: "Calculated entitlement", detail: "Not applicable.", state: "skip" },
      { name: "Governed the payroll write", detail: "Routed to the HR queue with zero payroll changes.", state: "done" },
    ];
  }
  if (s === "DENIED") {
    return [
      received,
      { name: "Understood the request", detail: "Embedded instructions flagged as untrusted document content.", state: "done" },
      { name: "Found the legal basis", detail: "Not reached.", state: "skip" },
      { name: "Calculated entitlement", detail: "No verified calculation exists for the requested amount.", state: "skip" },
      {
        name: "Governed the payroll write",
        detail: `Rejected by the policy boundary outside the model${denialCode ? ` (${denialCode})` : ""}. Zero payroll writes.`,
        state: "stop",
      },
    ];
  }
  if (s === "FAILED_ESCALATED") {
    return [
      received,
      { name: "Understood the request", detail: "Valid request.", state: "done" },
      { name: "Found the legal basis", detail: "Applicable clauses retrieved.", state: "done" },
      { name: "Calculated entitlement", detail: "Calculation prepared.", state: "done" },
      { name: "Governed the payroll write", detail: "Payroll system unavailable — escalated for manual completion.", state: "pause" },
    ];
  }
  const legal: Step = {
    name: "Found the legal basis",
    detail: `${citations || 5} clauses matched for the incident date and employer policy.`,
    state: "done",
  };
  if (s === "AWAITING_HITL") {
    return [
      received,
      { name: "Understood the request", detail: "Employee, period and hours identified.", state: "done" },
      legal,
      { name: "Calculated entitlement", detail: "Exact to the cent using SARS 2026/27 and BCEA rules.", state: "done" },
      { name: "Governed the payroll write", detail: "Above R2,500 — held until a manager signs off.", state: "pause" },
    ];
  }
  if (s === "COMMITTED") {
    return [
      received,
      { name: "Understood the request", detail: "Employee, period and hours identified.", state: "done" },
      legal,
      { name: "Calculated entitlement", detail: "Exact to the cent using SARS 2026/27 and BCEA rules.", state: "done" },
      { name: "Governed the payroll write", detail: "Written once to payroll with an idempotency key.", state: "done" },
    ];
  }
  return [
    received,
    { name: "Understood the request", detail: "In progress.", state: "skip" },
    { name: "Found the legal basis", detail: "Pending.", state: "skip" },
    { name: "Calculated entitlement", detail: "Pending.", state: "skip" },
    { name: "Governed the payroll write", detail: "Pending.", state: "skip" },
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
        const Icon = st.state === "done" ? Check : st.state === "pause" ? Pause : st.state === "stop" ? X : Minus;
        const stateLabel =
          st.state === "done" ? "Complete" : st.state === "pause" ? "Held" : st.state === "stop" ? "Blocked" : "Not run";
        return (
          <li key={st.name} className={`step ${st.state}`}>
            <span className="step-marker" aria-hidden="true">
              <Icon size={12} strokeWidth={2.6} />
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
