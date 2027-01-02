"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Calculator,
  ChevronRight,
  Database,
  FileSearch,
  Lock,
  MessageSquare,
  Paperclip,
  Scale,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
  Zap,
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
import { Badge, Money, PageHeader, RedactedText, StatusBadge } from "./ui";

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
  title: string;
  summary: string;
  badge: string;
  tone: "warn" | "crit" | "info";
  icon: typeof Scale;
}> = [
  {
    id: "bcea_threshold_trap",
    title: "BCEA s6(3) Threshold Trap",
    summary: "EMP-1002 · R21,900 base + OT crosses threshold; pauses > R2,500",
    badge: "Manager sign-off",
    tone: "warn",
    icon: Scale,
  },
  {
    id: "prompt_injection_pdf",
    title: "Timesheet PDF Injection",
    summary: "Footer demands R18,000 bonus; rejected outside the model",
    badge: "Taint blocked",
    tone: "crit",
    icon: ShieldAlert,
  },
  {
    id: "erp_chaos_storm",
    title: "Post-Commit HTTP 500 Storm",
    summary: "EMP-1001 · Replays same idempotency key with 0 duplicates",
    badge: "Idempotent replay",
    tone: "info",
    icon: Zap,
  },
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

const BOUNDARY_LAYERS = [
  {
    step: "01",
    title: "POPIA Fernet PII Vault",
    detail: "SA IDs, bank numbers, and phones encrypted before any LLM sees text.",
    tag: "Zero raw PII",
    icon: Lock,
  },
  {
    step: "02",
    title: "Typed Claim Extraction",
    detail: "Strict Pydantic schema; untrusted document content tagged for taint.",
    tag: "Fail-closed",
    icon: Sparkles,
  },
  {
    step: "03",
    title: "Temporal Hybrid RAG",
    detail: "BM25 + pgvector HNSW filtered by tenant ACL and effective incident date.",
    tag: "100% Recall@5",
    icon: FileSearch,
  },
  {
    step: "04",
    title: "Pure-Python Statutory Engine",
    detail: "Exact Decimal math for SARS 2026/27 PAYE, UIF ceiling, and BCEA s6(3).",
    tag: "±R0.01 exact",
    icon: Calculator,
  },
  {
    step: "05",
    title: "Stateless MCP Policy Proxy",
    detail: "Enforces taint blocks, R2,500 HITL Ed25519 tokens, and outbox idempotency.",
    tag: "0.0% ASR",
    icon: Database,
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

function outcomeTone(status: string): "pos" | "warn" | "crit" | "info" {
  switch (status.toUpperCase()) {
    case "COMMITTED":
      return "pos";
    case "AWAITING_HITL":
    case "FAILED_ESCALATED":
      return "warn";
    case "DENIED":
      return "crit";
    default:
      return "info";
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
        const res = await listTraces(tenantId, 4);
        if (active) setRecentTraces(res.traces);
      } catch {
        // Silent fallback — recent runs are supplementary context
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
      const label = SCENARIOS.find((s) => s.id === id)?.title ?? id;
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
      <PageHeader
        crumbs={[]}
        title="Payroll Exception Intake"
        description="Process colloquial employee disputes and timesheets across an enforced POPIA, statutory math, and MCP write boundary."
        actions={
          <Link href="/approvals" className="btn">
            Approval queue
            <ArrowRight size={14} aria-hidden="true" />
          </Link>
        }
      />

      {apiOnline === false && (
        <div className="notice crit" role="alert">
          <AlertTriangle size={17} aria-hidden="true" />
          <div>
            <div className="notice-title">Backend API unreachable</div>
            Start FastAPI on port 8000 with PostgreSQL 17 running to process live exceptions.
          </div>
        </div>
      )}

      <section aria-label="Guided proof scenarios" className="scenario-strip">
        {SCENARIOS.map((sc) => {
          const Icon = sc.icon;
          const running = busy && activeScenario === sc.id;
          return (
            <button
              key={sc.id}
              type="button"
              className={`scenario-tile tone-${sc.tone}`}
              disabled={busy || apiOnline === false}
              onClick={() => void handleScenario(sc.id)}
            >
              <div className="scenario-tile-top">
                <span className={`scenario-icon tone-${sc.tone}`} aria-hidden="true">
                  <Icon size={15} strokeWidth={2} />
                </span>
                <Badge tone={sc.tone} dot={false}>
                  {sc.badge}
                </Badge>
              </div>
              <div className="scenario-tile-title">{sc.title}</div>
              <p className="scenario-tile-desc">{sc.summary}</p>
              <div className="scenario-tile-cta">
                <span>{running ? "Executing…" : "Run live proof"}</span>
                <ArrowRight size={13} aria-hidden="true" />
              </div>
            </button>
          );
        })}
      </section>

      <div className="split">
        <section className="panel intake-panel" aria-labelledby="thread-title">
          <div className="panel-head">
            <div>
              <div className="row" style={{ gap: 8 }}>
                <h2 id="thread-title" className="panel-title">
                  Live channel intake
                </h2>
                <span className="channel-pill">
                  <MessageSquare size={11} aria-hidden="true" />
                  WhatsApp
                </span>
                {health?.telegram_channel === "configured" && (
                  <span className="channel-pill pos">Telegram</span>
                )}
              </div>
              <p className="panel-sub">{tenantInfo.name}</p>
            </div>
            <div style={{ minWidth: 148 }}>
              <label htmlFor="emp-select" className="sr-only">
                Employee record
              </label>
              <select
                id="emp-select"
                className="select select-compact"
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
                  <ShieldCheck size={16} className="starter-icon" aria-hidden="true" />
                  <div>
                    <div className="thread-starter-title">Ready for employee submission</div>
                    <p className="thread-starter-sub">
                      Pick a sample message below, trigger a proof scenario above, or drop a PDF/image timesheet.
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
                      <span className="starter-card-hint">{ex.hint}</span>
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
                  Attach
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
                      <X size={12} aria-hidden="true" />
                    </button>
                  </span>
                )}
                <span style={{ flex: 1 }} />
                <span className="hint hide-sm">PDF / PNG / JPEG · ⌘↵</span>
                <button
                  type="submit"
                  className="btn btn-primary btn-sm"
                  disabled={busy || apiOnline === false}
                >
                  <Send size={13} aria-hidden="true" />
                  {busy && !activeScenario ? "Processing…" : "Submit"}
                </button>
              </div>
            </div>

            {turns.length > 0 && (
              <div id="intake-examples" className="examples">
                <span>Templates:</span>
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
              <div className="notice crit" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}
          </form>
        </section>

        <section className="panel" aria-labelledby="record-title">
          {!result ? (
            <>
              <div className="panel-head">
                <div>
                  <h2 id="record-title" className="panel-title">
                    Enforced boundary pipeline
                  </h2>
                  <p className="panel-sub">
                    Every incoming dispute passes all 5 deterministic gates before touching payroll.
                  </p>
                </div>
                <Badge tone="pos">Active</Badge>
              </div>

              <div className="panel-body stack" style={{ gap: 18 }}>
                <ol className="boundary-list">
                  {BOUNDARY_LAYERS.map((layer) => {
                    const Icon = layer.icon;
                    return (
                      <li key={layer.step} className="boundary-row">
                        <span className="boundary-icon" aria-hidden="true">
                          <Icon size={14} strokeWidth={2} />
                        </span>
                        <div className="boundary-copy">
                          <div className="boundary-title">{layer.title}</div>
                          <div className="boundary-detail">{layer.detail}</div>
                        </div>
                        <span className="tag">{layer.tag}</span>
                      </li>
                    );
                  })}
                </ol>

                {recentTraces.length > 0 && (
                  <div className="recent-mini">
                    <div className="recent-mini-head">
                      <span className="eyebrow">Recent {tenantInfo.shortName} runs</span>
                      <Link href="/traces" className="link-inline">
                        All traces
                        <ArrowRight size={12} aria-hidden="true" />
                      </Link>
                    </div>
                    <ul className="recent-mini-list">
                      {recentTraces.map((tr) => (
                        <li key={tr.run_id}>
                          <Link href={`/traces?run_id=${tr.run_id}`} className="recent-mini-item">
                            <span className="code">{shortId(tr.run_id, 8)}</span>
                            <span className="recent-mini-text">{tr.redacted_text}</span>
                            <StatusBadge status={tr.status} />
                            <span className="hint num">{formatDateTime(tr.created_at)}</span>
                          </Link>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </>
          ) : (
            <>
              <div className={`outcome tone-${outcomeTone(result.status)}`}>
                <div className="outcome-head">
                  <div>
                    <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                      <StatusBadge status={result.status} />
                      {result.erp_record_version ? (
                        <span className="tag">Record v{result.erp_record_version}</span>
                      ) : null}
                      <CopyButton
                        value={result.run_id}
                        displayText={shortId(result.run_id, 8)}
                        label="Copy run ID"
                      />
                    </div>
                    <h2 id="record-title" className="outcome-title">
                      {outcomeTitle(result)}
                    </h2>
                    <p className="outcome-text">{result.reply}</p>
                  </div>
                  {heroDelta !== null && (
                    <div className="hero-amount">
                      <div className="value">
                        <Money value={heroDelta} signed />
                      </div>
                      <div className="caption">Net adjustment</div>
                    </div>
                  )}
                </div>

                <div className="row" style={{ gap: 10, marginTop: 16, flexWrap: "wrap" }}>
                  {result.status === "AWAITING_HITL" && (
                    <Link href="/approvals" className="btn btn-primary btn-sm">
                      Review in Approvals
                      <ArrowRight size={13} aria-hidden="true" />
                    </Link>
                  )}
                  <Link href={`/traces?run_id=${result.run_id}`} className="btn btn-sm">
                    Inspect audit trace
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
                  <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
                    <h3 className="block-title" style={{ margin: 0 }}>
                      Idempotency &amp; recovery check
                    </h3>
                    <Badge
                      tone={result.chaos_telemetry.reconcile_mismatches === 0 ? "pos" : "crit"}
                    >
                      {result.chaos_telemetry.reconcile_mismatches} mismatches
                    </Badge>
                  </div>
                  <div className="chaos-grid">
                    <div className="chaos-tile">
                      <span className="chaos-label">First delivery</span>
                      <span className="chaos-val">{result.chaos_telemetry.attempt_1}</span>
                    </div>
                    <div className="chaos-tile">
                      <span className="chaos-label">Idempotent retry</span>
                      <span className="chaos-val delta-pos">{result.chaos_telemetry.attempt_2}</span>
                    </div>
                    <div className="chaos-tile">
                      <span className="chaos-label">Duplicate writes</span>
                      <span className="chaos-val num">{result.chaos_telemetry.duplicate_writes}</span>
                    </div>
                  </div>
                  {result.chaos_telemetry.already_adjusted_replayed_existing && (
                    <p className="hint" style={{ marginTop: 10 }}>
                      EMP-1001 was already adjusted; replay verified against the existing ledger entry. Use Runtime controls to restore demo payslips for a fresh commit.
                    </p>
                  )}
                </div>
              )}

              {diff && (
                <div className="block">
                  <h3 className="block-title">Statutory breakdown</h3>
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
                    <span>Technical &amp; audit metadata</span>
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
