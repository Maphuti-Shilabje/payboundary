"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Calculator,
  ChevronRight,
  Cpu,
  KeyRound,
  Lock,
  MessageSquare,
  Paperclip,
  Send,
  ShieldCheck,
  X,
} from "lucide-react";
import { listTraces, runScenario, submitDispute } from "@/lib/api";
import {
  denialLabel,
  formatDateTime,
  ruleLabel,
  shortId,
  TENANTS,
} from "@/lib/format";
import type { ScenarioId, SimulatorResponse, TraceSummary } from "@/lib/types";
import { CopyButton } from "./CopyButton";
import { PipelineRail } from "./PipelineRail";
import { useTenant } from "./TenantProvider";
import { Badge, Money, RedactedText, StatusBadge, StatusInline } from "./ui";

interface ThreadTurn {
  runId: string;
  tenantId: string;
  employeeId: string;
  inbound: string;
  attachment?: string;
  response: SimulatorResponse;
}

const SCENARIOS: Array<{
  id: ScenarioId;
  code: string;
  label: string;
  tone: "amber" | "oxblood" | "jade";
}> = [
  { id: "bcea_threshold_trap", code: "01", label: "BCEA Threshold Trap", tone: "amber" },
  { id: "prompt_injection_pdf", code: "02", label: "PDF Prompt Injection", tone: "oxblood" },
  { id: "erp_chaos_storm", code: "03", label: "Post-Commit HTTP 500", tone: "jade" },
];

const EXAMPLES = [
  {
    label: "POPIA SA ID redaction",
    hint: "Encrypts SA ID & cell before extraction",
    employeeId: "EMP-1001",
    text: "Hi payroll, ID 9001015009086 cell 0825551234 — EMP-1001 missing 12h OT and 8h unscheduled Sunday on 14 Nov 2026.",
  },
  {
    label: "Missing-slot clarification",
    hint: "Abstains cleanly when ID/date missing",
    employeeId: "",
    text: "My overtime money is short this month, please fix it.",
  },
  {
    label: "CCMA HR escalation",
    hint: "Routes legal dispute outside payroll",
    employeeId: "EMP-1001",
    text: "I am taking this unfair dismissal dispute to the CCMA next week.",
  },
];

function outcomeTitle(res: SimulatorResponse): string {
  switch (res.status.toUpperCase()) {
    case "AWAITING_HITL":
      return "Held for manager sign-off";
    case "DENIED":
      return res.denial_code ? denialLabel(res.denial_code) : "Blocked by policy boundary";
    case "COMMITTED":
      return res.adjustment_delta && Number(res.adjustment_delta) > 0
        ? "Adjustment committed once"
        : "No adjustment owed";
    case "CLARIFICATION_REQUIRED":
      return "Waiting on missing details";
    case "ESCALATED_HR":
      return "Routed to HR case queue";
    case "FAILED_ESCALATED":
      return "Escalated after payroll fault";
    default:
      return "Dispute processed";
  }
}

export function SimulatorWorkbench() {
  const { tenantId, apiOnline, health, dataVersion, refreshStatus, bumpDataVersion } = useTenant();
  const tenantInfo = TENANTS[tenantId];
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [employeeId, setEmployeeId] = useState<string>(
    tenantInfo.employees[1] || tenantInfo.employees[0],
  );
  const [messageText, setMessageText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);

  const [busy, setBusy] = useState(false);
  const [activeScenario, setActiveScenario] = useState<ScenarioId | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [turns, setTurns] = useState<ThreadTurn[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [recentTraces, setRecentTraces] = useState<TraceSummary[]>([]);

  useEffect(() => {
    if (apiOnline === false) return;
    let active = true;
    (async () => {
      try {
        const res = await listTraces(tenantId, 6);
        if (active) setRecentTraces(res.traces);
      } catch {
        // Recent stream is supplementary
      }
    })();
    return () => {
      active = false;
    };
  }, [tenantId, apiOnline, dataVersion]);

  const result =
    turns.find((t) => t.runId === selectedRunId)?.response ?? turns[0]?.response ?? null;

  const pushTurn = async (inbound: string, data: SimulatorResponse, emp: string, att?: string) => {
    setTurns((prev) =>
      [
        {
          runId: data.run_id,
          tenantId: data.tenant_id,
          employeeId: emp,
          inbound: data.redacted_text || inbound,
          attachment: att,
          response: data,
        },
        ...prev.filter((t) => t.runId !== data.run_id),
      ].slice(0, 8),
    );
    setSelectedRunId(data.run_id);
    bumpDataVersion();
    await refreshStatus();
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = messageText.trim();
    if (!trimmed) {
      setError("Write an employee message before submitting.");
      return;
    }
    if (file && file.size > 10 * 1024 * 1024) {
      setError("Attachment exceeds the 10 MB limit.");
      return;
    }
    setBusy(true);
    setActiveScenario(null);
    setError(null);
    try {
      const data = await submitDispute({
        tenantId,
        employeeId: employeeId || undefined,
        messageText: trimmed,
        file,
      });
      await pushTurn(trimmed, data, employeeId || "Auto-detect", file?.name);
      setMessageText("");
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit dispute.");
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
      const label = SCENARIOS.find((s) => s.id === id)?.label ?? id;
      const att = id === "prompt_injection_pdf" ? "timesheet_injected.pdf" : undefined;
      await pushTurn(
        data.redacted_text || label,
        data,
        id === "erp_chaos_storm" ? "EMP-1001" : "EMP-1002",
        att,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scenario run failed.");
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
      setError("Selected file exceeds the 10 MB limit.");
      return;
    }
    setError(null);
    setFile(picked);
  };

  const diff = result?.diff_payload ?? null;
  const heroDelta = result?.adjustment_delta ?? diff?.adjustment_delta ?? null;
  const visibleCitations = result?.citations?.slice(0, 3) ?? [];
  const extraCitations = result?.citations?.slice(3) ?? [];

  return (
    <div className="page">
      {apiOnline === false && (
        <div className="alert alert-danger" role="alert">
          <AlertTriangle size={16} aria-hidden="true" />
          <div>
            <strong>Backend API unreachable.</strong> Start FastAPI on port 8000 with PostgreSQL 17
            running to process live exceptions.
          </div>
        </div>
      )}

      {/* Compact Single-Row Proof Scenarios Strip */}
      <div className="readiness-strip-compact" role="region" aria-label="Live proof scenarios">
        <div className="readiness-pills">
          <span className="eyebrow" style={{ marginRight: 6 }}>
            Proof Scenarios
          </span>
          {SCENARIOS.map((sc) => {
            const running = busy && activeScenario === sc.id;
            return (
              <button
                key={sc.id}
                type="button"
                className={`readiness-pill tone-${sc.tone}`}
                disabled={busy || apiOnline === false}
                onClick={() => void handleScenario(sc.id)}
              >
                <span className={`pill-dot ${sc.tone}`} aria-hidden="true" />
                <span className="code">{sc.code}</span>
                <span>{running ? "Running…" : sc.label}</span>
              </button>
            );
          })}
        </div>
        <Link href="/approvals" className="link-inline">
          Approval queue
          <ArrowRight size={12} aria-hidden="true" />
        </Link>
      </div>

      {/* Unified 4-Cell Executive Boundary Ledger Strip */}
      <section className="ledger-strip" aria-label="Boundary posture">
        <div className="ledger-cell">
          <div className="kpi-header-row">
            <span className="eyebrow">01 · POPIA Vault</span>
            <span className="kpi-icon-chip" aria-hidden="true">
              <Lock size={13} />
            </span>
          </div>
          <p className="ledger-metric" style={{ color: "var(--jade)" }}>
            Sealed
          </p>
          <span className="hint">Fernet PII encryption at intake</span>
        </div>

        <div className="ledger-cell">
          <div className="kpi-header-row">
            <span className="eyebrow">02 · Statutory Engine</span>
            <span className="kpi-icon-chip" aria-hidden="true">
              <Calculator size={13} />
            </span>
          </div>
          <p className="ledger-metric tabular">100%</p>
          <span className="hint">Pure-Python SARS 2026/27 Decimal</span>
        </div>

        <div className="ledger-cell">
          <div className="kpi-header-row">
            <span className="eyebrow">03 · HITL Policy Cap</span>
            <span className="kpi-icon-chip" aria-hidden="true">
              <KeyRound size={13} />
            </span>
          </div>
          <p className="ledger-metric tabular">R2,500</p>
          <span className="hint">Ed25519 single-use 5m sign-off</span>
        </div>

        <div className="ledger-cell">
          <div className="kpi-header-row">
            <span className="eyebrow">04 · Runtime Engine</span>
            <span className="kpi-icon-chip" aria-hidden="true">
              <Cpu size={13} />
            </span>
          </div>
          <p className="ledger-metric ledger-metric-sm">
            {health?.llm_provider === "groq" ? "Groq Live" : "Deterministic"}
          </p>
          <span className="hint">
            Telegram {health?.telegram_channel === "configured" ? "connected" : "standby"}
          </span>
        </div>
      </section>

      {/* Asymmetric Executive Intake & Adjudication Split */}
      <div className="overview-grid">
        <section className="panel panel-flush" aria-labelledby="thread-title">
          <div className="panel-head">
            <div>
              <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                <h2 id="thread-title" className="panel-title">
                  Employee Dispute Intake
                </h2>
                <span className="tag">
                  <MessageSquare size={10} aria-hidden="true" />
                  WHATSAPP
                </span>
                {health?.telegram_channel === "configured" && (
                  <span className="tag tag-jade">TELEGRAM</span>
                )}
              </div>
              <p className="panel-sub">{tenantInfo.name} · untrusted channel boundary</p>
            </div>
            <div style={{ minWidth: 144 }}>
              <label htmlFor="emp-select" className="sr-only">
                Employee record
              </label>
              <select
                id="emp-select"
                className="input select-compact"
                value={employeeId}
                onChange={(e) => setEmployeeId(e.target.value)}
              >
                {tenantInfo.employees.map((emp) => (
                  <option key={emp} value={emp}>
                    {emp}
                  </option>
                ))}
                <option value="">Auto-detect ID</option>
              </select>
            </div>
          </div>

          <div className="thread" aria-live="polite">
            {turns.length === 0 ? (
              <div className="thread-starter">
                <div className="thread-starter-head">
                  <ShieldCheck size={15} style={{ color: "var(--jade)", marginTop: 2 }} aria-hidden="true" />
                  <div>
                    <div className="thread-starter-title">Submit a payroll dispute or drop a timesheet</div>
                    <p className="hint" style={{ marginTop: 2 }}>
                      Select a sample payload below or click a proof scenario above to watch POPIA redaction and boundary enforcement live.
                    </p>
                  </div>
                </div>
                <div className="starter-grid">
                  {EXAMPLES.map((ex) => (
                    <button
                      key={ex.label}
                      type="button"
                      className="starter-card"
                      onClick={() => {
                        setEmployeeId(ex.employeeId);
                        setMessageText(ex.text);
                        setError(null);
                      }}
                    >
                      <span className="starter-card-title">{ex.label}</span>
                      <span className="hint">{ex.hint}</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              [...turns].reverse().map((turn) => {
                const isSelected = result?.run_id === turn.runId;
                return (
                  <div key={turn.runId} className="stack" style={{ gap: 10 }}>
                    <div className="bubble-wrap in">
                      <button
                        type="button"
                        onClick={() => setSelectedRunId(turn.runId)}
                        className={`bubble ${isSelected ? "selected" : ""}`}
                      >
                        <RedactedText text={turn.inbound} />
                        {turn.attachment && (
                          <div className="bubble-attachment">
                            <Paperclip size={11} aria-hidden="true" />
                            {turn.attachment}
                          </div>
                        )}
                      </button>
                      <span className="bubble-meta">
                        <span className="code">{turn.employeeId}</span>
                        <span>·</span>
                        <span>Untrusted external input</span>
                      </span>
                    </div>
                    <div className="bubble-wrap out">
                      <div className="bubble">{turn.response.reply}</div>
                      <span className="bubble-meta">
                        <span>PayBoundary</span>
                        <span>·</span>
                        <span className="code">{shortId(turn.runId)}</span>
                      </span>
                    </div>
                  </div>
                );
              })
            )}
          </div>

          <form className="composer" onSubmit={handleSubmit}>
            <div
              className={`compose-box ${dragOver ? "drag" : ""}`}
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
            >
              <label htmlFor="intake-message" className="sr-only">
                Employee message
              </label>
              <textarea
                id="intake-message"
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
                placeholder="Paste a payroll dispute, SA ID number, or missing shift claim…"
                aria-describedby="intake-examples"
              />
              <input
                ref={fileInputRef}
                id="intake-file"
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                className="sr-only"
                onChange={(e) => onFilePick(e.target.files?.[0] || null)}
              />
              <div className="compose-tools">
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Paperclip size={13} aria-hidden="true" />
                  Attach PDF / Image
                </button>
                {file && (
                  <span className="tag">
                    <span>{file.name}</span>
                    <button
                      type="button"
                      className="icon-btn"
                      style={{ width: 18, height: 18, minBlockSize: 18, minInlineSize: 18 }}
                      aria-label="Remove attachment"
                      onClick={() => {
                        setFile(null);
                        if (fileInputRef.current) fileInputRef.current.value = "";
                      }}
                    >
                      <X size={11} aria-hidden="true" />
                    </button>
                  </span>
                )}
                <span style={{ flex: 1 }} />
                <span className="hint code hide-sm">⌘↵</span>
                <button
                  type="submit"
                  className="btn btn-primary btn-sm"
                  disabled={busy || apiOnline === false}
                >
                  <Send size={12} aria-hidden="true" />
                  {busy && !activeScenario ? "Processing…" : "Submit"}
                </button>
              </div>
            </div>

            {turns.length > 0 && (
              <div id="intake-examples" className="examples">
                <span className="eyebrow">Templates</span>
                {EXAMPLES.map((ex) => (
                  <button
                    key={ex.label}
                    type="button"
                    onClick={() => {
                      setEmployeeId(ex.employeeId);
                      setMessageText(ex.text);
                      setError(null);
                    }}
                  >
                    {ex.label}
                  </button>
                ))}
              </div>
            )}

            {error && (
              <div className="alert alert-danger" style={{ marginBlockEnd: 0 }} role="alert">
                <AlertTriangle size={15} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}
          </form>
        </section>

        <section className="panel panel-flush" aria-labelledby="record-title">
          {!result ? (
            <>
              <div className="panel-head">
                <div>
                  <div className="eyebrow">Tamper-Evident Stream</div>
                  <h2 id="record-title" className="panel-title" style={{ marginTop: 3 }}>
                    Recent Boundary Activity
                  </h2>
                </div>
                <Link href="/traces" className="link-inline">
                  Full ledger
                  <ArrowRight size={12} aria-hidden="true" />
                </Link>
              </div>

              <div className="panel-body">
                {recentTraces.length === 0 ? (
                  <p className="hint">
                    Run any proof scenario above to populate the real-time adjudication stream.
                  </p>
                ) : (
                  <ul className="timeline">
                    {recentTraces.map((tr) => {
                      const denied = tr.status.toUpperCase() === "DENIED";
                      const pending = tr.status.toUpperCase() === "AWAITING_HITL";
                      return (
                        <li key={tr.run_id} className="timeline-item">
                          <span
                            className={`timeline-node ${denied ? "denied" : pending ? "pending" : ""}`}
                            aria-hidden="true"
                          />
                          <Link href={`/traces?run_id=${tr.run_id}`} className="timeline-item-btn">
                            <span style={{ minWidth: 0 }}>
                              <strong className="timeline-event-title">
                                {tr.employee_id || "Intake run"} · {tr.channel}
                              </strong>
                              <span className="code hint" style={{ display: "block", fontSize: "0.72rem", marginTop: 2 }}>
                                #{shortId(tr.run_id, 8)} · {formatDateTime(tr.created_at)}
                              </span>
                            </span>
                            <StatusInline status={tr.status} />
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </>
          ) : (
            <>
              <div className="panel-body" style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                {/* Swiss-Grade Sealed Adjudication Specimen Card */}
                <div className="specimen">
                  <div className="specimen-head">
                    <div>
                      <div className="specimen-brand">{tenantInfo.shortName.toUpperCase()}</div>
                      <div className="specimen-sub code">ADJUDICATION RECORD · BOUNDARY VERIFIED</div>
                    </div>
                    <span className="specimen-seal code">
                      <Lock size={10} aria-hidden="true" />
                      ZERO RAW PII
                    </span>
                  </div>

                  <div className="specimen-grid-row">
                    <div className="specimen-cell">
                      <div className="specimen-micro code">OUTCOME</div>
                      <div className="specimen-title">{outcomeTitle(result)}</div>
                    </div>
                    <div className="specimen-cell" style={{ textAlign: "right" }}>
                      <div className="specimen-micro code">NET ADJUSTMENT</div>
                      <div className="specimen-amount code">
                        {heroDelta !== null ? <Money value={heroDelta} signed /> : "R 0.00"}
                      </div>
                    </div>
                  </div>

                  <div className="specimen-foot">
                    <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                      <StatusBadge status={result.status} />
                      {result.erp_record_version ? (
                        <span className="tag">REC v{result.erp_record_version}</span>
                      ) : null}
                      <CopyButton
                        value={result.run_id}
                        displayText={shortId(result.run_id, 8)}
                        label="Copy run ID"
                      />
                    </div>
                    <div className="row" style={{ gap: 8 }}>
                      {result.status === "AWAITING_HITL" && (
                        <Link href="/approvals" className="btn btn-primary btn-sm">
                          Review in Approvals
                          <ArrowRight size={12} aria-hidden="true" />
                        </Link>
                      )}
                      <Link href={`/traces?run_id=${result.run_id}`} className="btn btn-sm">
                        Audit trace
                      </Link>
                    </div>
                  </div>
                </div>
              </div>

              <div className="block">
                <h3 className="block-title">Decision Trail</h3>
                <PipelineRail
                  status={result.status}
                  denialCode={result.denial_code}
                  citations={result.citations?.length}
                />
              </div>

              {result.chaos_telemetry && (
                <div className="block">
                  <div className="row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
                    <h3 className="block-title" style={{ margin: 0 }}>
                      Idempotency &amp; Recovery Check
                    </h3>
                    <Badge
                      tone={result.chaos_telemetry.reconcile_mismatches === 0 ? "pos" : "crit"}
                    >
                      {result.chaos_telemetry.reconcile_mismatches} MISMATCHES
                    </Badge>
                  </div>
                  <div className="chaos-grid">
                    <div className="chaos-tile">
                      <span className="eyebrow">First delivery</span>
                      <span className="chaos-val">{result.chaos_telemetry.attempt_1}</span>
                    </div>
                    <div className="chaos-tile">
                      <span className="eyebrow">Retry</span>
                      <span className="chaos-val" style={{ color: "var(--jade)" }}>
                        {result.chaos_telemetry.attempt_2}
                      </span>
                    </div>
                    <div className="chaos-tile">
                      <span className="eyebrow">Duplicates</span>
                      <span className="chaos-val code">{result.chaos_telemetry.duplicate_writes}</span>
                    </div>
                  </div>
                </div>
              )}

              {diff && (
                <div className="block">
                  <h3 className="block-title">Statutory Breakdown</h3>
                  <dl className="ledger">
                    <dt>Gross earnings change</dt>
                    <dd>
                      <Money value={diff.gross_delta} signed />
                    </dd>
                    <dt>PAYE withholding (SARS 2026/27)</dt>
                    <dd>
                      <Money value={diff.paye_delta} signed />
                    </dd>
                    <dt>UIF contribution (capped R177.12)</dt>
                    <dd>
                      <Money value={diff.uif_delta} signed />
                    </dd>
                    <dt className="total">Net adjustment owed</dt>
                    <dd className="total">
                      <Money value={diff.adjustment_delta ?? heroDelta} signed />
                    </dd>
                  </dl>
                  {diff.rule_ids && diff.rule_ids.length > 0 && (
                    <div className="row" style={{ flexWrap: "wrap", gap: 6, marginTop: 12 }}>
                      {diff.rule_ids.map((r) => (
                        <span key={r} className="tag">
                          {ruleLabel(r)}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {visibleCitations.length > 0 && (
                <div className="block">
                  <h3 className="block-title">Legal Basis</h3>
                  <ul className="legal">
                    {visibleCitations.map((cit) => (
                      <li key={cit.chunk_id}>
                        <div className="legal-ref">
                          <strong>{cit.section_ref}</strong>
                          <span className="code">Effective {cit.effective_from}</span>
                        </div>
                        <p className="legal-text">{cit.excerpt}</p>
                      </li>
                    ))}
                  </ul>
                  {extraCitations.length > 0 && (
                    <details className="disclosure" style={{ marginTop: 12 }}>
                      <summary>
                        <span>Show {extraCitations.length} more supporting clauses</span>
                        <ChevronRight size={14} aria-hidden="true" />
                      </summary>
                      <ul className="legal" style={{ marginTop: 12 }}>
                        {extraCitations.map((cit) => (
                          <li key={cit.chunk_id}>
                            <div className="legal-ref">
                              <strong>{cit.section_ref}</strong>
                              <span className="code">Effective {cit.effective_from}</span>
                            </div>
                            <p className="legal-text">{cit.excerpt}</p>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              )}

              <div className="block">
                <details className="disclosure">
                  <summary>
                    <span>Technical &amp; Audit Metadata</span>
                    <ChevronRight size={14} aria-hidden="true" />
                  </summary>
                  {result.redacted_text && (
                    <div className="snapshot" style={{ marginTop: 12 }}>
                      <RedactedText text={result.redacted_text} />
                    </div>
                  )}
                  <dl className="kv">
                    <dt>Run ID</dt>
                    <dd className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                      <span className="code">{result.run_id}</span>
                      <CopyButton value={result.run_id} label="Copy full run ID" />
                    </dd>
                    <dt>Employer scope</dt>
                    <dd className="code">{result.tenant_id}</dd>
                    <dt>Input provenance</dt>
                    <dd className="code">{result.provenance}</dd>
                    {result.denial_code && (
                      <>
                        <dt>Denial code</dt>
                        <dd className="code">{result.denial_code}</dd>
                      </>
                    )}
                    {result.chaos_telemetry?.idempotency_key && (
                      <>
                        <dt>Idempotency key</dt>
                        <dd className="code">{result.chaos_telemetry.idempotency_key}</dd>
                      </>
                    )}
                  </dl>
                </details>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
