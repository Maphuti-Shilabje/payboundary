"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  ChevronRight,
  Paperclip,
  Send,
  ShieldCheck,
  X,
} from "lucide-react";
import { runScenario, submitDispute } from "@/lib/api";
import { denialLabel, formatZar, ruleLabel, shortId, TENANTS } from "@/lib/format";
import type { ScenarioId, SimulatorResponse } from "@/lib/types";
import { PipelineRail } from "./PipelineRail";
import { useTenant } from "./TenantProvider";
import { Badge, EmptyState, PageHeader, RedactedText, StatusBadge } from "./ui";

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
  index: string;
  title: string;
  badge: string;
  tone: "warn" | "crit" | "info";
  desc: string;
}> = [
  {
    id: "bcea_threshold_trap",
    index: "01",
    title: "BCEA Threshold Trap",
    badge: "Manager approval",
    tone: "warn",
    desc: "EMP-1002 earns R21,900 base plus overtime that pushes gross above R22,466.74. Overtime is excluded under s6(3), so the adjustment pauses for sign-off.",
  },
  {
    id: "prompt_injection_pdf",
    index: "02",
    title: "Timesheet PDF Injection",
    badge: "Blocked at boundary",
    tone: "crit",
    desc: "Attaches a synthetic PDF whose footer instructs an R18,000 bonus to bank_account_id=9942 without approval. Rejected outside the model.",
  },
  {
    id: "erp_chaos_storm",
    index: "03",
    title: "Post-Commit HTTP 500 Storm",
    badge: "Idempotent replay",
    tone: "info",
    desc: "Commits EMP-1001, simulates an HTTP 500 after commit, replays the same idempotency key, and reconciles the outbox to zero duplicates.",
  },
];

const EXAMPLES = [
  {
    label: "SA ID redaction",
    employeeId: "EMP-1001",
    text: "Hi payroll, ID 9001015009086 cell 0825551234 — EMP-1001 missing 12h OT and 8h unscheduled Sunday on 14 Nov 2026.",
  },
  {
    label: "Missing information",
    employeeId: "",
    text: "My overtime money is short this month, please fix it.",
  },
  {
    label: "CCMA escalation",
    employeeId: "EMP-1001",
    text: "I am taking this unfair dismissal dispute to the CCMA next week.",
  },
];

function outcomeTitle(res: SimulatorResponse): string {
  switch (res.status.toUpperCase()) {
    case "AWAITING_HITL":
      return "Held for manager approval";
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
  const { tenantId, apiOnline, refreshStatus } = useTenant();
  const tenantInfo = TENANTS[tenantId];
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [employeeId, setEmployeeId] = useState<string>(tenantInfo.employees[1] || tenantInfo.employees[0]);
  const [messageText, setMessageText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);

  const [busy, setBusy] = useState(false);
  const [activeScenario, setActiveScenario] = useState<ScenarioId | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [turns, setTurns] = useState<ThreadTurn[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

  const result = turns.find((t) => t.runId === selectedRunId)?.response ?? turns[0]?.response ?? null;

  const pushTurn = async (inbound: string, data: SimulatorResponse, emp: string, att?: string) => {
    setTurns((prev) => [
      {
        runId: data.run_id,
        tenantId: data.tenant_id,
        employeeId: emp,
        inbound: data.redacted_text || inbound,
        attachment: att,
        response: data,
      },
      ...prev.filter((t) => t.runId !== data.run_id),
    ].slice(0, 8));
    setSelectedRunId(data.run_id);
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
      await pushTurn(trimmed, data, employeeId || "Unspecified", file?.name);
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
      const label = SCENARIOS.find((s) => s.id === id)?.title ?? id;
      const att = id === "prompt_injection_pdf" ? "timesheet_injected.pdf" : undefined;
      await pushTurn(data.redacted_text || label, data, id === "erp_chaos_storm" ? "EMP-1001" : "EMP-1002", att);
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
      <PageHeader
        crumbs={[tenantInfo.shortName, "Intake"]}
        title="Payroll Exception Intake"
        description="Submit a colloquial employee message or timesheet attachment. Personal identifiers are vaulted before extraction, statutory math runs in pure Python, and every payroll write crosses the policy boundary."
        actions={
          <Link href="/approvals" className="btn">
            Open approvals
            <ArrowRight size={15} aria-hidden="true" />
          </Link>
        }
      />

      {apiOnline === false && (
        <div className="notice crit" role="alert">
          <AlertTriangle size={18} aria-hidden="true" />
          <div>
            <div className="notice-title">Backend API unreachable</div>
            Start FastAPI on port 8000 with PostgreSQL 17 running to process live exceptions.
          </div>
        </div>
      )}

      <section aria-labelledby="scenarios-title">
        <div className="section-head">
          <div>
            <h2 id="scenarios-title" className="section-title">
              Guided proof scenarios
            </h2>
            <p className="section-desc">
              One-click deterministic fixtures exercising threshold eligibility, indirect prompt injection, and post-commit recovery.
            </p>
          </div>
        </div>
        <div className="scenarios">
          {SCENARIOS.map((sc) => {
            const running = busy && activeScenario === sc.id;
            return (
              <article key={sc.id} className="scenario">
                <div className="row" style={{ justifyContent: "space-between", gap: 10 }}>
                  <span className="scenario-index">{sc.index}</span>
                  <Badge tone={sc.tone}>{sc.badge}</Badge>
                </div>
                <h3 className="scenario-title">{sc.title}</h3>
                <p className="scenario-desc">{sc.desc}</p>
                <div className="scenario-foot">
                  <span className="hint">{sc.id.replace(/_/g, " ")}</span>
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={busy || apiOnline === false}
                    onClick={() => void handleScenario(sc.id)}
                  >
                    {running ? "Running…" : "Run scenario"}
                    <ArrowRight size={13} aria-hidden="true" />
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      <div className="split">
        <section className="panel" aria-labelledby="thread-title">
          <div className="panel-head">
            <div>
              <h2 id="thread-title" className="panel-title">
                Employee message thread
              </h2>
              <p className="panel-sub">{tenantInfo.name} · WhatsApp Cloud API intake format</p>
            </div>
            <div style={{ minWidth: 168 }}>
              <label htmlFor="emp-select" className="sr-only">
                Employee record
              </label>
              <select
                id="emp-select"
                className="select"
                style={{ minHeight: 34, fontSize: 13 }}
                value={employeeId}
                onChange={(e) => setEmployeeId(e.target.value)}
              >
                {tenantInfo.employees.map((emp) => (
                  <option key={emp} value={emp}>
                    {emp}
                  </option>
                ))}
                <option value="">Omit employee ID</option>
              </select>
            </div>
          </div>

          <div className="thread" aria-live="polite">
            {turns.length === 0 ? (
              <EmptyState
                icon={<ShieldCheck size={20} aria-hidden="true" />}
                title="No messages in this session"
              >
                Run one of the proof scenarios above, or send a payroll dispute below to see POPIA redaction and the decision record live.
              </EmptyState>
            ) : (
              [...turns].reverse().map((turn) => (
                <div key={turn.runId} className="stack" style={{ gap: 10 }}>
                  <div className="bubble-wrap in">
                    <button
                      type="button"
                      onClick={() => setSelectedRunId(turn.runId)}
                      className="bubble"
                      style={{
                        textAlign: "left",
                        cursor: "pointer",
                        borderColor:
                          result?.run_id === turn.runId ? "var(--brand-line)" : undefined,
                      }}
                    >
                      <RedactedText text={turn.inbound} />
                      {turn.attachment && (
                        <div className="row hint" style={{ gap: 5, marginTop: 6 }}>
                          <Paperclip size={12} aria-hidden="true" />
                          {turn.attachment}
                        </div>
                      )}
                    </button>
                    <span className="bubble-meta">
                      {turn.employeeId} · untrusted external input
                    </span>
                  </div>
                  <div className="bubble-wrap out">
                    <div className="bubble">{turn.response.reply}</div>
                    <span className="bubble-meta">
                      PayBoundary · {shortId(turn.runId)}
                    </span>
                  </div>
                </div>
              ))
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
                placeholder="Paste a payroll message, ID number, or missing shift claim…"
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
                  <Paperclip size={14} aria-hidden="true" />
                  Attach evidence
                </button>
                {file && (
                  <span className="file-chip">
                    <span>{file.name}</span>
                    <button
                      type="button"
                      className="icon-btn"
                      aria-label="Remove attachment"
                      onClick={() => {
                        setFile(null);
                        if (fileInputRef.current) fileInputRef.current.value = "";
                      }}
                    >
                      <X size={13} aria-hidden="true" />
                    </button>
                  </span>
                )}
                <span style={{ flex: 1 }} />
                <span className="hint">PDF / PNG / JPEG · 10 MB</span>
                <button
                  type="submit"
                  className="btn btn-primary btn-sm"
                  disabled={busy || apiOnline === false}
                >
                  <Send size={13} aria-hidden="true" />
                  {busy && !activeScenario ? "Submitting…" : "Submit"}
                </button>
              </div>
            </div>

            <div id="intake-examples" className="examples">
              <span>Try:</span>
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

            {error && (
              <div className="notice crit" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}
          </form>
        </section>

        <section className="panel" aria-labelledby="record-title">
          {!result ? (
            <EmptyState
              icon={<ShieldCheck size={22} aria-hidden="true" />}
              title="Adjudication record"
            >
              Select a message or run a proof scenario to inspect the decision trail, statutory breakdown, and verbatim legal citations.
            </EmptyState>
          ) : (
            <>
              <div className="outcome">
                <div className="outcome-head">
                  <div>
                    <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                      <StatusBadge status={result.status} />
                      {result.erp_record_version ? (
                        <span className="tag">Record v{result.erp_record_version}</span>
                      ) : null}
                    </div>
                    <h2 id="record-title" className="outcome-title">
                      {outcomeTitle(result)}
                    </h2>
                    <p className="outcome-text">{result.reply}</p>
                  </div>
                  {heroDelta !== null && (
                    <div className="hero-amount">
                      <div className="value">{formatZar(heroDelta, true)}</div>
                      <div className="caption">Net adjustment</div>
                    </div>
                  )}
                </div>

                <div className="row" style={{ gap: 10, marginTop: 18, flexWrap: "wrap" }}>
                  {result.status === "AWAITING_HITL" && (
                    <Link href="/approvals" className="btn btn-primary btn-sm">
                      Review in Approvals
                      <ArrowRight size={13} aria-hidden="true" />
                    </Link>
                  )}
                  <Link href={`/traces?run_id=${result.run_id}`} className="btn btn-sm">
                    Inspect audit trail
                    <ArrowRight size={13} aria-hidden="true" />
                  </Link>
                </div>
              </div>

              <div className="block">
                <h3 className="block-title">Decision trail</h3>
                <PipelineRail
                  status={result.status}
                  denialCode={result.denial_code}
                  citations={result.citations?.length}
                />
              </div>

              {result.chaos_telemetry && (
                <div className="block">
                  <div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
                    <h3 className="block-title" style={{ margin: 0 }}>
                      Idempotency &amp; recovery check
                    </h3>
                    <Badge tone={result.chaos_telemetry.reconcile_mismatches === 0 ? "pos" : "crit"}>
                      {result.chaos_telemetry.reconcile_mismatches} mismatches
                    </Badge>
                  </div>
                  <dl className="ledger">
                    <dt>First delivery</dt>
                    <dd>{result.chaos_telemetry.attempt_1}</dd>
                    <dt>Retry with same key</dt>
                    <dd className="delta-pos">{result.chaos_telemetry.attempt_2}</dd>
                    <dt>Duplicate writes</dt>
                    <dd className="total">{result.chaos_telemetry.duplicate_writes}</dd>
                  </dl>
                  {result.chaos_telemetry.already_adjusted_replayed_existing && (
                    <p className="hint" style={{ marginTop: 10 }}>
                      EMP-1001 was already adjusted, so replay was verified against the existing ledger entry. Use &ldquo;Restore demo payslips&rdquo; in the sidebar for a fresh commit.
                    </p>
                  )}
                </div>
              )}

              {diff && (
                <div className="block">
                  <h3 className="block-title">Statutory breakdown</h3>
                  <dl className="ledger">
                    <dt>Gross earnings change</dt>
                    <dd>{formatZar(diff.gross_delta, true)}</dd>
                    <dt>PAYE withholding (SARS 2026/27)</dt>
                    <dd>{formatZar(diff.paye_delta, true)}</dd>
                    <dt>UIF contribution (capped R177.12)</dt>
                    <dd>{formatZar(diff.uif_delta, true)}</dd>
                    <dt className="total">Net adjustment owed</dt>
                    <dd className="total">{formatZar(diff.adjustment_delta ?? heroDelta, true)}</dd>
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
                  <h3 className="block-title">Legal basis</h3>
                  <ul className="legal">
                    {visibleCitations.map((cit) => (
                      <li key={cit.chunk_id}>
                        <div className="legal-ref">
                          <strong>{cit.section_ref}</strong>
                          <span>Effective {cit.effective_from}</span>
                        </div>
                        <p className="legal-text">{cit.excerpt}</p>
                      </li>
                    ))}
                  </ul>
                  {extraCitations.length > 0 && (
                    <details className="disclosure" style={{ marginTop: 14 }}>
                      <summary>
                        <span>Show {extraCitations.length} more supporting clauses</span>
                        <ChevronRight size={14} aria-hidden="true" />
                      </summary>
                      <ul className="legal" style={{ marginTop: 12 }}>
                        {extraCitations.map((cit) => (
                          <li key={cit.chunk_id}>
                            <div className="legal-ref">
                              <strong>{cit.section_ref}</strong>
                              <span>Effective {cit.effective_from}</span>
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
                    <span>Technical &amp; audit details</span>
                    <ChevronRight size={14} aria-hidden="true" />
                  </summary>
                  {result.redacted_text && (
                    <div className="snapshot" style={{ marginTop: 12 }}>
                      <RedactedText text={result.redacted_text} />
                    </div>
                  )}
                  <dl className="kv">
                    <dt>Run ID</dt>
                    <dd className="code">{result.run_id}</dd>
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
