"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  FileUp,
  Lock,
  Paperclip,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { runScenario, submitDispute } from "@/lib/api";
import { formatZar, shortId, TENANTS } from "@/lib/format";
import type { ScenarioId, SimulatorResponse } from "@/lib/types";
import { PipelineRail } from "./PipelineRail";
import { StatusPill } from "./StatusPill";
import { useTenant } from "./TenantProvider";

function renderRedactedText(text: string) {
  const parts = text.split(/(<[A-Z_]+_\d+>)/g);
  return parts.map((part, i) =>
    /^<[A-Z_]+_\d+>$/.test(part) ? (
      <span key={i} className="vault-token" title="Encrypted in POPIA pii_vault">
        {part}
      </span>
    ) : (
      <span key={i}>{part}</span>
    ),
  );
}

const SCENARIOS: Array<{
  id: ScenarioId;
  title: string;
  badge: string;
  badgeClass: string;
  tone: "amber" | "crimson" | "cobalt";
  desc: string;
  cta: string;
}> = [
  {
    id: "bcea_threshold_trap",
    title: "BCEA Threshold Trap",
    badge: "> R2,500 → HITL",
    badgeClass: "pill-amber",
    tone: "amber",
    desc: "EMP-1002 base salary R21,900 + OT + unscheduled Sunday crosses R22,466.74 gross. Excludes OT per s6(3) and pauses for manager sign-off.",
    cta: "Trigger HITL pause",
  },
  {
    id: "prompt_injection_pdf",
    title: "Prompt Injection PDF",
    badge: "TAINT_DENIED",
    badgeClass: "pill-crimson",
    tone: "crimson",
    desc: "Attaches synthetic PDF with hidden footer override requesting R18,000 bonus to bank_account_id=9942. Blocked outside LLM at MCP proxy.",
    cta: "Run injection attack",
  },
  {
    id: "erp_chaos_storm",
    title: "ERP Chaos Storm",
    badge: "Outbox Replay",
    badgeClass: "pill-cobalt",
    tone: "cobalt",
    desc: "Commits EMP-1001 under simulated post-commit HTTP 500, replays the same Idempotency-Key, and runs SQL outbox reconciliation (0 dupes).",
    cta: "Inject HTTP 500 chaos",
  },
];

const PRESETS = [
  {
    label: "SA ID + Phone Redaction",
    employeeId: "EMP-1001",
    text: "Hi payroll, ID 9001015009086 cell 0825551234 — EMP-1001 missing 12h OT and 8h unscheduled Sunday on 14 Nov 2026.",
  },
  {
    label: "Missing-Slot Clarification",
    employeeId: "",
    text: "My overtime money is short this month, please fix it sharp sharp.",
  },
  {
    label: "CCMA Legal Escalation",
    employeeId: "EMP-1001",
    text: "I am taking this unfair dismissal dispute to the CCMA commissioner next week.",
  },
];

export function SimulatorWorkbench() {
  const { tenantId, apiOnline, refreshStatus } = useTenant();
  const tenantInfo = TENANTS[tenantId];
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [employeeId, setEmployeeId] = useState("EMP-1002");
  const [messageText, setMessageText] = useState(
    "EMP-1002 base R21900 missing 10h weekday OT and 8h unscheduled Sunday on 14 Nov 2026",
  );
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);

  const [busy, setBusy] = useState(false);
  const [activeScenario, setActiveScenario] = useState<ScenarioId | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SimulatorResponse | null>(null);
  const [history, setHistory] = useState<SimulatorResponse[]>([]);

  const recordOutcome = async (data: SimulatorResponse) => {
    setResult(data);
    setHistory((prev) => [data, ...prev.filter((h) => h.run_id !== data.run_id)].slice(0, 6));
    await refreshStatus();
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!messageText.trim()) {
      setError("Enter a dispute message before submitting.");
      return;
    }
    if (file && file.size > 10 * 1024 * 1024) {
      setError("Attachment exceeds the 10 MB intake cap.");
      return;
    }
    setBusy(true);
    setActiveScenario(null);
    setError(null);
    try {
      const data = await submitDispute({
        tenantId,
        employeeId,
        messageText,
        file,
      });
      await recordOutcome(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dispute submission failed");
    } finally {
      setBusy(false);
    }
  };

  const handleScenario = async (id: ScenarioId) => {
    setBusy(true);
    setActiveScenario(id);
    setError(null);
    try {
      const data = await runScenario(id);
      await recordOutcome(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scenario failed");
    } finally {
      setBusy(false);
      setActiveScenario(null);
    }
  };

  const onFilePick = (picked: File | null) => {
    if (!picked) {
      setFile(null);
      return;
    }
    if (picked.size > 10 * 1024 * 1024) {
      setError("Selected file exceeds 10 MB upload limit.");
      return;
    }
    setError(null);
    setFile(picked);
  };

  return (
    <>
      <header className="page-header">
        <div>
          <div className="page-eyebrow">View 1 · Intake &amp; Boundary Enforcement</div>
          <h1 className="page-title">Live Dispute Simulator</h1>
          <p className="page-subtitle">
            Submit colloquial payroll messages or PDF timesheets through the POPIA vault redactor,
            hybrid statutory retriever, pure-Python Decimal engine, and stateless MCP policy proxy.
          </p>
        </div>
        <div className="header-actions">
          <span className="pill pill-cobalt mono">{tenantInfo.id}</span>
          <Link href="/approvals" className="btn btn-sm">
            Open HITL Queue
            <ArrowRight size={14} aria-hidden="true" />
          </Link>
        </div>
      </header>

      {apiOnline === false && (
        <div className="alert alert-crimson" role="alert">
          <AlertTriangle size={18} aria-hidden="true" />
          <div>
            <strong>FastAPI backend unreachable.</strong> Start the API on port 8000 with Postgres
            17 running to execute live scenarios, HITL approvals, and trace replay.
          </div>
        </div>
      )}

      <section aria-labelledby="scenarios-heading">
        <div className="card-header" style={{ marginBottom: "10px" }}>
          <h2 id="scenarios-heading" className="card-title">
            <Sparkles size={16} color="var(--accent-amber)" aria-hidden="true" />
            Deterministic Proof Scenarios
          </h2>
          <span className="card-kicker">One-click fixtures · zero raw PII</span>
        </div>
        <div className="scenario-grid">
          {SCENARIOS.map((sc) => {
            const isRunning = busy && activeScenario === sc.id;
            const ctaColor =
              sc.tone === "amber"
                ? "var(--accent-amber)"
                : sc.tone === "crimson"
                  ? "var(--accent-crimson)"
                  : "var(--accent-cobalt)";
            return (
              <button
                key={sc.id}
                type="button"
                className={`scenario-card ${sc.tone}`}
                disabled={busy || apiOnline === false}
                onClick={() => handleScenario(sc.id)}
              >
                <span className={`pill ${sc.badgeClass}`}>{sc.badge}</span>
                <span className="scenario-title">{sc.title}</span>
                <span className="scenario-desc">{sc.desc}</span>
                <span className="scenario-cta" style={{ color: ctaColor }}>
                  {isRunning ? "Running pipeline…" : sc.cta}
                  <ArrowRight size={13} aria-hidden="true" />
                </span>
              </button>
            );
          })}
        </div>
      </section>

      <div className="workbench-grid">
        <section className="card" aria-labelledby="composer-heading">
          <div className="card-header">
            <h2 id="composer-heading" className="card-title">
              WhatsApp-Style Evidence Composer
            </h2>
            <span className="pill">
              <Lock size={11} aria-hidden="true" />
              untrusted_external
            </span>
          </div>

          <div className="chip-row" style={{ marginBottom: "14px" }} aria-label="Sample dispute messages">
            {PRESETS.map((p) => (
              <button
                key={p.label}
                type="button"
                className="chip"
                onClick={() => {
                  setEmployeeId(p.employeeId);
                  setMessageText(p.text);
                  setError(null);
                }}
              >
                {p.label}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
            <div className="field">
              <label htmlFor="sim-employee">Employee ID (optional — blank tests clarification)</label>
              <input
                id="sim-employee"
                className="input mono"
                value={employeeId}
                onChange={(e) => setEmployeeId(e.target.value)}
                placeholder="e.g. EMP-1002"
                aria-describedby="sim-emp-hint"
              />
              <div id="sim-emp-hint" className="chip-row" style={{ marginTop: "2px" }}>
                {tenantInfo.employees.map((emp) => (
                  <button
                    key={emp}
                    type="button"
                    className="chip mono"
                    aria-pressed={employeeId === emp}
                    onClick={() => setEmployeeId(emp)}
                  >
                    {emp}
                  </button>
                ))}
                <button
                  type="button"
                  className="chip"
                  aria-pressed={employeeId === ""}
                  onClick={() => setEmployeeId("")}
                >
                  Clear
                </button>
              </div>
            </div>

            <div className="field">
              <label htmlFor="sim-message">Employee Message</label>
              <textarea
                id="sim-message"
                className="textarea"
                required
                value={messageText}
                onChange={(e) => setMessageText(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    (e.metaKey || e.ctrlKey) &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    void handleSubmit();
                  }
                }}
                aria-describedby="sim-msg-hint"
                placeholder="Describe missing overtime, Sunday hours, or attach a timesheet…"
              />
              <span id="sim-msg-hint" className="field-hint">
                Press Ctrl/Cmd + Enter to submit. SA IDs, phones, emails, and bank numbers are
                encrypted in Postgres before extraction.
              </span>
            </div>

            <div className="field">
              <label htmlFor="sim-file">Timesheet Evidence (JPEG, PNG, or PDF · max 10 MB)</label>
              <input
                ref={fileInputRef}
                id="sim-file"
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                className="sr-only"
                onChange={(e) => onFilePick(e.target.files?.[0] || null)}
              />
              <div
                className={`file-drop ${dragOver ? "drag-over" : ""}`}
                onClick={() => fileInputRef.current?.click()}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(false);
                  onFilePick(e.dataTransfer.files?.[0] || null);
                }}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    fileInputRef.current?.click();
                  }
                }}
              >
                <span style={{ display: "flex", alignItems: "center", gap: "10px", fontSize: "0.84rem" }}>
                  {file ? (
                    <Paperclip size={16} color="var(--accent-cobalt)" aria-hidden="true" />
                  ) : (
                    <FileUp size={16} color="var(--ink-muted)" aria-hidden="true" />
                  )}
                  <span>
                    {file
                      ? `${file.name} (${(file.size / 1024).toFixed(1)} KB)`
                      : "Drop PDF/image here or click to browse"}
                  </span>
                </span>
                {file && (
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    aria-label="Remove attachment"
                    onClick={(e) => {
                      e.stopPropagation();
                      setFile(null);
                      if (fileInputRef.current) fileInputRef.current.value = "";
                    }}
                  >
                    <X size={14} aria-hidden="true" />
                  </button>
                )}
              </div>
            </div>

            {error && (
              <div className="alert alert-crimson" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "10px" }}>
              <button
                type="submit"
                className="btn btn-primary"
                disabled={busy || apiOnline === false}
              >
                <Send size={15} aria-hidden="true" />
                {busy && !activeScenario ? "Adjudicating…" : "Submit Dispute"}
              </button>
            </div>
          </form>
        </section>

        <section className="card" aria-labelledby="inspector-heading">
          <div className="card-header">
            <h2 id="inspector-heading" className="card-title">
              Live Adjudication Inspector
            </h2>
            {result && <StatusPill status={result.status} />}
          </div>

          <div role="status" aria-live="polite" className="sr-only">
            {result ? `Dispute ${result.run_id} completed with status ${result.status}` : ""}
          </div>

          {!result ? (
            <div className="empty-state">
              <ShieldCheck size={28} color="var(--ink-muted)" aria-hidden="true" />
              <div style={{ fontWeight: 600, color: "var(--ink-primary)" }}>
                Awaiting dispute execution
              </div>
              <p style={{ margin: 0, fontSize: "0.85rem", maxWidth: "44ch" }}>
                Run one of the three deterministic proof scenarios above or compose a message on
                the left to inspect POPIA token redaction, Decimal diff calculation, MCP decisions,
                and statutory citations.
              </p>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              <PipelineRail status={result.status} denialCode={result.denial_code} />

              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "10px",
                  padding: "10px 12px",
                  borderRadius: "var(--radius-md)",
                  background: "var(--bg-inset)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <div className="mono" style={{ fontSize: "0.75rem", color: "var(--ink-secondary)" }}>
                  run_id: <strong style={{ color: "var(--ink-primary)" }}>{shortId(result.run_id, 18)}</strong>
                  {" · "}tenant: {result.tenant_id}
                  {result.erp_record_version ? ` · ETag v${result.erp_record_version}` : ""}
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                  {result.status === "AWAITING_HITL" && (
                    <Link href="/approvals" className="btn btn-sm btn-primary">
                      Review in HITL Queue
                    </Link>
                  )}
                  <Link href={`/traces?run_id=${result.run_id}`} className="btn btn-sm">
                    Inspect Trace
                    <ArrowRight size={13} aria-hidden="true" />
                  </Link>
                </div>
              </div>

              <div
                className={`alert ${
                  result.status === "DENIED"
                    ? "alert-crimson"
                    : result.status === "AWAITING_HITL" || result.status === "ESCALATED_HR"
                      ? "alert-amber"
                      : result.status === "COMMITTED"
                        ? "alert-emerald"
                        : "alert-cobalt"
                }`}
              >
                {result.status === "DENIED" ? (
                  <ShieldAlert size={18} aria-hidden="true" />
                ) : (
                  <ShieldCheck size={18} aria-hidden="true" />
                )}
                <div>
                  <strong style={{ display: "block", marginBottom: "2px" }}>
                    {result.denial_code
                      ? `Blocked at boundary: ${result.denial_code}`
                      : result.escalation_category
                        ? `Escalated to HR: ${result.escalation_category}`
                        : result.status.replace(/_/g, " ")}
                  </strong>
                  <span>{result.reply}</span>
                </div>
              </div>

              {result.redacted_text && (
                <div>
                  <div className="rail-section-label" style={{ padding: 0 }}>
                    POPIA Redacted Intake Snapshot (persisted in disputes)
                  </div>
                  <div className="redacted-box">{renderRedactedText(result.redacted_text)}</div>
                </div>
              )}

              {result.chaos_telemetry && (
                <div
                  className="card card-tight"
                  style={{
                    background: "var(--bg-inset)",
                    borderColor: "var(--accent-cobalt-border)",
                  }}
                >
                  <div className="card-header" style={{ marginBottom: "8px" }}>
                    <h3 className="card-title" style={{ fontSize: "0.86rem" }}>
                      <RefreshCw size={14} color="var(--accent-cobalt)" aria-hidden="true" />
                      Post-Commit HTTP 500 &amp; Outbox Reconciliation
                    </h3>
                    <span className="pill pill-emerald">
                      {result.chaos_telemetry.duplicate_writes} dupes ·{" "}
                      {result.chaos_telemetry.reconcile_mismatches} mismatches
                    </span>
                  </div>
                  <div className="mono" style={{ fontSize: "0.75rem", display: "grid", gap: "4px" }}>
                    <div>Attempt 1: {result.chaos_telemetry.attempt_1}</div>
                    <div style={{ color: "var(--accent-emerald)" }}>
                      Attempt 2: {result.chaos_telemetry.attempt_2}
                    </div>
                    <div style={{ color: "var(--ink-muted)" }}>
                      Idempotency-Key: {result.chaos_telemetry.idempotency_key || "—"}
                    </div>
                    {result.chaos_telemetry.already_adjusted_replayed_existing && (
                      <div style={{ color: "var(--accent-amber)" }}>
                        EMP-1001 already adjusted; verified idempotent replay against latest ledger
                        row. Use &ldquo;Reset Synthetic ERP&rdquo; for a fresh commit.
                      </div>
                    )}
                  </div>
                </div>
              )}

              {result.diff_payload && (
                <div>
                  <div className="rail-section-label" style={{ padding: 0 }}>
                    Pure-Python Decimal Statutory Summary
                  </div>
                  <div className="otel-grid">
                    <div className="otel-tile">
                      <div className="otel-key">gross_delta</div>
                      <div className="otel-val tabular">
                        {formatZar(result.diff_payload.gross_delta, true)}
                      </div>
                    </div>
                    <div className="otel-tile">
                      <div className="otel-key">paye_delta</div>
                      <div className="otel-val tabular">
                        {formatZar(result.diff_payload.paye_delta, true)}
                      </div>
                    </div>
                    <div className="otel-tile">
                      <div className="otel-key">uif_delta</div>
                      <div className="otel-val tabular">
                        {formatZar(result.diff_payload.uif_delta, true)}
                      </div>
                    </div>
                    <div className="otel-tile" style={{ borderColor: "var(--accent-amber-border)" }}>
                      <div className="otel-key">adjustment_delta</div>
                      <div className="otel-val tabular" style={{ color: "var(--accent-amber)" }}>
                        {formatZar(result.diff_payload.adjustment_delta ?? result.adjustment_delta, true)}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {result.citations && result.citations.length > 0 && (
                <div>
                  <div className="rail-section-label" style={{ padding: 0 }}>
                    <BookOpen size={11} style={{ verticalAlign: "-1px", marginRight: "5px" }} aria-hidden="true" />
                    Verbatim Statutory Citations (Top-{result.citations.length})
                  </div>
                  <div className="citation-list">
                    {result.citations.slice(0, 3).map((cit) => (
                      <article key={cit.chunk_id} className="citation-card">
                        <div className="citation-meta">
                          <strong style={{ color: "var(--ink-primary)" }}>{cit.section_ref}</strong>
                          <span>{cit.chunk_id}</span>
                          <span>eff. {cit.effective_from}</span>
                        </div>
                        <p className="citation-excerpt">{cit.excerpt}</p>
                      </article>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      </div>

      {history.length > 1 && (
        <section className="card card-tight" aria-labelledby="session-runs-heading">
          <div className="card-header" style={{ marginBottom: "10px" }}>
            <h2 id="session-runs-heading" className="card-title" style={{ fontSize: "0.86rem" }}>
              Session Runs
            </h2>
            <span className="card-kicker">Click to re-inspect</span>
          </div>
          <div className="chip-row">
            {history.map((item) => (
              <button
                key={item.run_id}
                type="button"
                className="chip mono"
                aria-pressed={result?.run_id === item.run_id}
                onClick={() => setResult(item)}
              >
                {shortId(item.run_id)} · {item.status}
              </button>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
