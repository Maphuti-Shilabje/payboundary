"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  ShieldAlert,
  XCircle,
} from "lucide-react";

export function StatusPill({ status }: { status: string | null | undefined }) {
  const s = (status || "UNKNOWN").toUpperCase();

  if (s === "COMMITTED" || s === "APPROVED" || s === "ALLOW" || s === "PASS" || s === "OK") {
    return (
      <span className="pill pill-emerald">
        <CheckCircle2 size={12} aria-hidden="true" />
        {s}
      </span>
    );
  }
  if (s === "AWAITING_HITL" || s === "PENDING" || s === "STALE_SUPERSEDED") {
    return (
      <span className="pill pill-amber">
        <Clock size={12} aria-hidden="true" />
        {s.replace(/_/g, " ")}
      </span>
    );
  }
  if (s === "DENIED" || s === "REJECTED" || s === "DENY" || s === "FAIL" || s === "ERROR") {
    return (
      <span className="pill pill-crimson">
        <ShieldAlert size={12} aria-hidden="true" />
        {s}
      </span>
    );
  }
  if (s === "ESCALATED_HR" || s === "FAILED_ESCALATED" || s === "EXPIRED") {
    return (
      <span className="pill pill-amber">
        <AlertTriangle size={12} aria-hidden="true" />
        {s.replace(/_/g, " ")}
      </span>
    );
  }
  if (s === "CLARIFICATION_REQUIRED") {
    return (
      <span className="pill pill-cobalt">
        <HelpCircle size={12} aria-hidden="true" />
        CLARIFY
      </span>
    );
  }
  if (s === "NONE") {
    return <span className="pill">NONE</span>;
  }
  return (
    <span className="pill">
      <XCircle size={12} aria-hidden="true" />
      {s.replace(/_/g, " ")}
    </span>
  );
}
