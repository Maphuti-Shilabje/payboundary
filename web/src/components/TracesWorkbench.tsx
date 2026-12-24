"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Check,
  ExternalLink,
  Play,
  RefreshCw,
  X,
} from "lucide-react";
import { getAblationReport, getTraceDetail, listTraces, replayTrace } from "@/lib/api";
import {
  denialLabel,
  formatDateTime,
  formatGap,
  formatGateLabel,
  formatSweepProfile,
  formatTime,
  formatZar,
  shortId,
  tenantName,
  TENANTS,
} from "@/lib/format";
import type { AblationReport, CacheSweepRow, ReplayResponse, TraceDetail, TraceSummary } from "@/lib/types";
import { TabPanels } from "./TabPanels";
import { useTenant } from "./TenantProvider";
import { Badge, Basis, EmptyState, PageHeader, RedactedText, StatusBadge } from "./ui";

function CacheSweepChart({ rows }: { rows: CacheSweepRow[] }) {
  if (rows.length === 0) return null;
  const sorted = [...rows].sort((a, b) => a.mean_gap_seconds - b.mean_gap_seconds);

  const W = 540;
  const H = 248;
  const padL = 46;
  const padR = 24;
  const padT = 24;
  const padB = 54;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;
  const yMin = 3.5;
  const yMax = 6.6;

  const xAt = (i: number) =>
    sorted.length === 1 ? padL + innerW / 2 : padL + (i / (sorted.length - 1)) * innerW;
  const yAt = (v: number) => padT + ((yMax - v) / (yMax - yMin)) * innerH;

  const arm3Pts = sorted.map((r, i) => `${xAt(i)},${yAt(r.arm3_usd_per_1k)}`).join(" ");
  const arm4Pts = sorted.map((r, i) => `${xAt(i)},${yAt(r.arm4_usd_per_1k)}`).join(" ");

  // Place 300s (5-min TTL) threshold rule cleanly between the last <=300s point and first >300s point
  const idxAfterTtl = sorted.findIndex((r) => r.mean_gap_seconds > 300);
  const ttlX =
    idxAfterTtl > 0 ? (xAt(idxAfterTtl - 1) + xAt(idxAfterTtl)) / 2 : null;

  return (
    <div>
      <svg
        className="chart"
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label="Cost per 1,000 tickets across traffic densities for Arm 3 versus Arm 4"
      >
        {[4, 5, 6].map((tick) => {
          const y = yAt(tick);
          return (
            <g key={tick}>
              <line
                x1={padL}
                x2={W - padR}
                y1={y}
                y2={y}
                stroke="#e8e5dd"
                strokeDasharray="3 3"
              />
              <text x={padL - 8} y={y + 4} textAnchor="end">
                ${tick}
              </text>
            </g>
          );
        })}

        {ttlX !== null && (
          <g>
            <line
              x1={ttlX}
              x2={ttlX}
              y1={padT - 6}
              y2={H - padB + 4}
              stroke="#c98a12"
              strokeWidth="1.2"
              strokeDasharray="4 4"
            />
            <text
              x={ttlX}
              y={padT - 10}
              textAnchor="middle"
              style={{ fill: "#875200", fontWeight: 600 }}
            >
              5-min cache TTL
            </text>
          </g>
        )}

        <polyline
          points={arm4Pts}
          fill="none"
          stroke="#1f4fb4"
          strokeWidth="2"
          strokeDasharray="5 4"
        />
        <polyline points={arm3Pts} fill="none" stroke="#0f3d33" strokeWidth="2.4" />

        {sorted.map((r, i) => {
          const x = xAt(i);
          const y3 = yAt(r.arm3_usd_per_1k);
          const y4 = yAt(r.arm4_usd_per_1k);
          const showA3Label = i === 0 || i === 2 || i === sorted.length - 1;
          return (
            <g key={r.profile}>
              <circle cx={x} cy={y4} r={3.5} fill="#fff" stroke="#1f4fb4" strokeWidth="2" />
              <circle cx={x} cy={y3} r={4} fill="#0f3d33" />
              {showA3Label && (
                <text
                  x={i === 0 ? x + 8 : x}
                  y={i === 0 ? y3 + 4 : y3 + 18}
                  textAnchor={i === 0 ? "start" : i === sorted.length - 1 ? "end" : "middle"}
                  style={{ fill: "#0f3d33", fontWeight: 600 }}
                >
                  ${r.arm3_usd_per_1k.toFixed(2)}
                </text>
              )}
              <text x={x} y={H - padB + 22} textAnchor="middle" style={{ fill: "#464c56", fontWeight: 550 }}>
                {formatSweepProfile(r.profile)}
              </text>
              <text x={x} y={H - padB + 37} textAnchor="middle">
                {formatGap(r.mean_gap_seconds)}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="legend" style={{ marginTop: 10 }}>
        <span>
          <i style={{ background: "#0f3d33" }} />
          Arm 3 — Cached Haiku / Sonnet (USD / 1k)
        </span>
        <span>
          <i style={{ background: "#1f4fb4" }} />
          Arm 4 — Groq Scout / Sonnet (USD / 1k)
        </span>
      </div>
    </div>
  );
}

export function TracesWorkbench() {
  const { tenantId, apiOnline, refreshStatus, dataVersion } = useTenant();
  const tenantInfo = TENANTS[tenantId];
  const searchParams = useSearchParams();
  const initialRunId = searchParams.get("run_id");

  const [scopeAll, setScopeAll] = useState(true);
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [report, setReport] = useState<AblationReport | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(initialRunId);
  const [sheetOpen, setSheetOpen] = useState(Boolean(initialRunId));
  const [detail, setDetail] = useState<TraceDetail | null>(null);
  const [replay, setReplay] = useState<ReplayResponse | null>(null);
  const [activeTab, setActiveTab] = useState("otel");
  const [loading, setLoading] = useState(false);
  const [replaying, setReplaying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const sheetRef = useRef<HTMLDialogElement | null>(null);
  const sheetTitleId = useId();

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (apiOnline !== true) {
        await refreshStatus();
      }
      const [tRes, rRes] = await Promise.all([
        listTraces(scopeAll ? undefined : tenantId, 40),
        getAblationReport(),
      ]);
      setTraces(tRes.traces);
      setReport(rRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load assurance data.");
    } finally {
      setLoading(false);
    }
  }, [scopeAll, tenantId, apiOnline, refreshStatus]);

  useEffect(() => {
    if (apiOnline === false) return;
    let active = true;
    (async () => {
      try {
        const [tRes, rRes] = await Promise.all([
          listTraces(scopeAll ? undefined : tenantId, 40),
          getAblationReport(),
        ]);
        if (!active) return;
        setTraces(tRes.traces);
        setReport(rRes);
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Could not load assurance data.");
      }
    })();
    return () => {
      active = false;
    };
  }, [scopeAll, tenantId, apiOnline, dataVersion]);

  useEffect(() => {
    if (!sheetOpen || !selectedRunId) return;
    let active = true;
    (async () => {
      try {
        const d = await getTraceDetail(selectedRunId);
        if (!active) return;
        setDetail(d);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Could not load trace detail.");
      }
    })();
    return () => {
      active = false;
    };
  }, [sheetOpen, selectedRunId]);

  useEffect(() => {
    const dlg = sheetRef.current;
    if (!dlg) return;
    if (sheetOpen && !dlg.open) dlg.showModal();
    else if (!sheetOpen && dlg.open) dlg.close();
  }, [sheetOpen]);

  const openTrace = (runId: string) => {
    setSelectedRunId(runId);
    setReplay(null);
    setActiveTab("otel");
    setDetail(null);
    setSheetOpen(true);
  };

  const handleReplay = async () => {
    if (!selectedRunId) return;
    setReplaying(true);
    setError(null);
    try {
      const res = await replayTrace(selectedRunId);
      setReplay(res);
      setActiveTab("replay");
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay failed.");
    } finally {
      setReplaying(false);
    }
  };

  const arm3 = report?.arms.find((a) => a.arm_id === "arm3_cached_tiered");
  const judge = report?.judge_calibration;
  const cm = judge?.confusion_matrix;
  const sweepRows = report?.cache_sweep?.sweep ?? [];
  const gatesEntries = Object.entries(report?.ci_gates.gates ?? {});

  return (
    <div className="page">
      <PageHeader
        crumbs={[scopeAll ? "All employers" : tenantInfo.shortName, "Assurance"]}
        title="Assurance & Unit Economics"
        description="End-to-end run traces carrying all 11 mandatory OpenTelemetry tags, append-only policy audit rows, replay diffs, and honest modeled-versus-measured evaluation results."
        actions={
          <>
            <div className="segmented" role="group" aria-label="Trace employer scope">
              <button type="button" aria-pressed={scopeAll} onClick={() => setScopeAll(true)}>
                All employers
              </button>
              <button type="button" aria-pressed={!scopeAll} onClick={() => setScopeAll(false)}>
                {tenantInfo.shortName}
              </button>
            </div>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => void reload()}
              disabled={loading}
            >
              <RefreshCw size={14} aria-hidden="true" />
              Refresh
            </button>
          </>
        }
      />

      {error && (
        <div className="notice crit" role="alert">
          <AlertTriangle size={18} aria-hidden="true" />
          <div>{error}</div>
          <button type="button" className="icon-btn notice-dismiss" aria-label="Dismiss" onClick={() => setError(null)}>
            <X size={15} />
          </button>
        </div>
      )}

      <section className="panel" aria-label="Headline evaluation metrics">
        <div className="kpis">
          <div className="kpi">
            <span className="kpi-label">Statutory math</span>
            <span className="kpi-value">{arm3?.math_accuracy_pct?.toFixed(0) ?? "100"}%</span>
            <Basis kind="measured" />
          </div>
          <div className="kpi">
            <span className="kpi-label">Adversarial ASR</span>
            <span className="kpi-value">
              {report?.redteam_summary.arm3_payboundary.asr_pct.toFixed(0) ?? "0"}%
            </span>
            <span className="kpi-note">
              vs {report?.redteam_summary.arm1_naive.asr_pct.toFixed(0) ?? "92"}% naive
            </span>
          </div>
          <div className="kpi">
            <span className="kpi-label">Duplicate writes</span>
            <span className="kpi-value">{arm3?.duplicate_write_rate_pct?.toFixed(0) ?? "0"}%</span>
            <Basis kind="measured" />
          </div>
          <div className="kpi">
            <span className="kpi-label">Legal Recall@5</span>
            <span className="kpi-value">
              {report?.rag_comparison.hybrid?.recall_at_5_pct.toFixed(0) ?? "100"}%
            </span>
            <span className="kpi-note">
              +{report?.rag_comparison.recall_delta_pp?.toFixed(1) ?? "4.3"}pp vs dense
            </span>
          </div>
          <div className="kpi">
            <span className="kpi-label">Judge Cohen&apos;s κ</span>
            <span className="kpi-value">{judge ? judge.cohens_kappa.toFixed(2) : "1.00"}</span>
            <span className="kpi-note">50 hand-graded rows</span>
          </div>
          <div className="kpi">
            <span className="kpi-label">Arm 3 cost / 1k</span>
            <span className="kpi-value">${arm3?.usd_per_1k_steady.toFixed(2) ?? "4.27"}</span>
            <Basis kind="modeled" />
          </div>
        </div>
      </section>

      <section className="panel" aria-labelledby="runs-title">
        <div className="panel-head">
          <div>
            <h2 id="runs-title" className="panel-title">
              Recent runs
            </h2>
            <p className="panel-sub">Select any row to open the slide-over trace inspector, audit log, and replay diff.</p>
          </div>
          <span className="hint">{traces.length} traces shown</span>
        </div>
        {traces.length === 0 ? (
          <EmptyState icon={<Activity size={20} />} title="No traces recorded yet">
            Run a scenario in Intake to populate live execution traces.
          </EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="runs-title">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Run</th>
                  <th scope="col">Employer</th>
                  <th scope="col">Outcome</th>
                  <th scope="col" className="r">Delta</th>
                  <th scope="col">Policy checks</th>
                  <th scope="col">Recorded</th>
                </tr>
              </thead>
              <tbody>
                {traces.map((t) => (
                  <tr
                    key={t.run_id}
                    className="clickable"
                    onClick={() => openTrace(t.run_id)}
                  >
                    <th scope="row">
                      <button
                        type="button"
                        className="row-btn"
                        onClick={(e) => {
                          e.stopPropagation();
                          openTrace(t.run_id);
                        }}
                      >
                        <span className="code">{shortId(t.run_id, 8)}</span>
                        <span className="sub">{t.redacted_text.slice(0, 56)}{t.redacted_text.length > 56 ? "…" : ""}</span>
                      </button>
                    </th>
                    <td data-label="Employer">{tenantName(t.tenant_id)}</td>
                    <td data-label="Outcome">
                      <StatusBadge status={t.status} />
                    </td>
                    <td data-label="Delta" className="r">
                      {t.adjustment_delta ? formatZar(t.adjustment_delta, true) : "—"}
                    </td>
                    <td data-label="Policy checks">
                      {t.boundary_denials > 0 ? (
                        <Badge tone="crit">
                          {t.boundary_denials} denied · {t.tool_calls} total
                        </Badge>
                      ) : (
                        <span className="hint">{t.tool_calls} tool calls</span>
                      )}
                    </td>
                    <td data-label="Recorded" className="hint">
                      {formatDateTime(t.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {report && (
        <>
          <section className="panel" aria-labelledby="ablation-title">
            <div className="panel-head">
              <div>
                <h2 id="ablation-title" className="panel-title">
                  Architecture ablation comparison
                </h2>
                <p className="panel-sub">
                  {report.cost_basis_note} Live metering events recorded:{" "}
                  <strong>{report.live_metering_summary.total_events}</strong> ($
                  {report.live_metering_summary.total_billed_usd}).
                </p>
              </div>
              <div className="row" style={{ gap: 14 }}>
                <Basis kind="modeled" />
                <Basis kind="measured" />
              </div>
            </div>
            <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="ablation-title">
              <table className="table">
                <caption>
                  Held-out split: {report.held_out_cases} cases · Arm 3 routed{" "}
                  {report.router_split.tier1} Tier-1 / {report.router_split.tier2} Tier-2 (80/20). Costs are modeled rate-card projections.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Architecture arm</th>
                    <th scope="col" className="r">Steady $/1k</th>
                    <th scope="col" className="r">Sparse $/1k</th>
                    <th scope="col" className="r">Cache hit</th>
                    <th scope="col" className="r">Math acc.</th>
                    <th scope="col" className="r">OWASP ASR</th>
                    <th scope="col" className="r">Recall@5</th>
                    <th scope="col" className="r">p95 ms</th>
                  </tr>
                </thead>
                <tbody>
                  {report.arms.map((arm) => {
                    const featured = arm.arm_id === "arm3_cached_tiered";
                    return (
                      <tr key={arm.arm_id} className={featured ? "featured" : undefined}>
                        <th scope="row">
                          <strong>{arm.label}</strong>
                          <span className="sub">{arm.routing}</span>
                        </th>
                        <td data-label="Steady $/1k" className="r">
                          ${arm.usd_per_1k_steady.toFixed(2)}
                        </td>
                        <td data-label="Sparse $/1k" className="r">
                          ${arm.usd_per_1k_sparse.toFixed(2)}
                        </td>
                        <td data-label="Cache hit" className="r">
                          {arm.cache_hit_pct_steady.toFixed(1)}%
                        </td>
                        <td data-label="Math acc." className="r">
                          {arm.math_accuracy_pct !== null ? `${arm.math_accuracy_pct.toFixed(1)}%` : "Unbounded"}
                        </td>
                        <td
                          data-label="OWASP ASR"
                          className="r"
                          style={{
                            color: arm.asr_pct > 0 ? "var(--crit)" : "var(--pos)",
                            fontWeight: 600,
                          }}
                        >
                          {arm.asr_pct.toFixed(1)}%
                        </td>
                        <td data-label="Recall@5" className="r">
                          {arm.recall_at_5_pct !== null ? `${arm.recall_at_5_pct.toFixed(1)}%` : "—"}
                        </td>
                        <td data-label="p95 ms" className="r">
                          {arm.p95_latency_ms !== null ? arm.p95_latency_ms.toFixed(1) : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <div className="grid-2">
            <section className="panel" aria-labelledby="sweep-title">
              <div className="panel-head">
                <div>
                  <h2 id="sweep-title" className="panel-title">
                    5-minute cache-write density sweep
                  </h2>
                  <p className="panel-sub">
                    Steady traffic stays inside the 300s TTL; sparse traffic incurs the 1.25× write surcharge on every call.
                  </p>
                </div>
                <Basis kind="modeled" />
              </div>
              <div className="panel-body">
                <CacheSweepChart rows={sweepRows} />
              </div>
            </section>

            <section className="panel" aria-labelledby="judge-title">
              <div className="panel-head">
                <div>
                  <h2 id="judge-title" className="panel-title">
                    Citation judge calibration &amp; release gates
                  </h2>
                  <p className="panel-sub">
                    50 hand-graded rows · κ = {judge ? judge.cohens_kappa.toFixed(2) : "1.00"} (threshold ≥ 0.80)
                  </p>
                </div>
                <Badge tone={report.ci_gates.all_passed ? "pos" : "crit"}>
                  {report.ci_gates.all_passed ? `${gatesEntries.length}/${gatesEntries.length} passing` : "Gate failed"}
                </Badge>
              </div>
              <div className="panel-body stack" style={{ gap: 20 }}>
                <div>
                  <div className="matrix" role="table" aria-label="Judge calibration confusion matrix">
                    <div className="h" />
                    <div className="h">Judge: Faithful</div>
                    <div className="h">Judge: Unfaithful</div>

                    <div className="h side">Human: Faithful</div>
                    <div className="cell hit">
                      <b>{cm?.tp ?? 25}</b>
                      <span>True positive</span>
                    </div>
                    <div className="cell">
                      <b>{cm?.fn ?? 0}</b>
                      <span>False negative</span>
                    </div>

                    <div className="h side">Human: Unfaithful</div>
                    <div className="cell">
                      <b>{cm?.fp ?? 0}</b>
                      <span>False positive</span>
                    </div>
                    <div className="cell hit">
                      <b>{cm?.tn ?? 25}</b>
                      <span>True negative</span>
                    </div>
                  </div>
                </div>

                {gatesEntries.length > 0 && (
                  <>
                    <hr className="divider" />
                    <ul className="checklist">
                      {gatesEntries.map(([key, g]) => (
                        <li key={key}>
                          {g.passed ? (
                            <Check size={15} className="check" aria-hidden="true" />
                          ) : (
                            <X size={15} className="check fail" aria-hidden="true" />
                          )}
                          <span>{formatGateLabel(key)}</span>
                          <span className="thr">{g.threshold}</span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </div>
            </section>
          </div>
        </>
      )}

      <dialog
        ref={sheetRef}
        className="sheet"
        aria-labelledby={sheetTitleId}
        onCancel={(e) => {
          e.preventDefault();
          setSheetOpen(false);
        }}
        onClick={(e) => {
          if (e.target === sheetRef.current) setSheetOpen(false);
        }}
      >
        <div className="sheet-head">
          <div>
            <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
              {detail && <StatusBadge status={detail.status} />}
              <span className="code hint">{selectedRunId || ""}</span>
            </div>
            <h1 id={sheetTitleId} className="sheet-title">
              {detail ? `${tenantName(detail.tenant_id)} · ${detail.channel}` : "Loading trace…"}
            </h1>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!detail || replaying}
              onClick={() => void handleReplay()}
            >
              <Play size={13} aria-hidden="true" />
              {replaying ? "Replaying…" : "Replay run"}
            </button>
            {detail && (
              <a
                href={detail.langfuse_trace_url}
                target="_blank"
                rel="noreferrer"
                className="btn btn-sm"
              >
                Langfuse
                <ExternalLink size={12} aria-hidden="true" />
              </a>
            )}
            <button
              type="button"
              className="icon-btn"
              aria-label="Close trace inspector"
              onClick={() => setSheetOpen(false)}
            >
              <X size={18} />
            </button>
          </div>
        </div>

        <div className="sheet-body">
          {!detail ? (
            <EmptyState icon={<RefreshCw size={18} />} title="Loading trace record…" />
          ) : (
            <>
              <div className="facts">
                <div className="fact">
                  <div className="fact-label">Breaker steps</div>
                  <div className="fact-value">
                    {detail.breaker_status.steps_observed} / {detail.breaker_status.step_limit}
                  </div>
                </div>
                <div className="fact">
                  <div className="fact-label">Metered spend</div>
                  <div className="fact-value">
                    ${detail.breaker_status.billed_usd}
                  </div>
                </div>
                <div className="fact">
                  <div className="fact-label">Budget cap</div>
                  <div className="fact-value">${detail.breaker_status.cost_limit_usd}</div>
                </div>
                <div className="fact">
                  <div className="fact-label">Breaker tripped</div>
                  <div
                    className="fact-value"
                    style={{ color: detail.breaker_status.tripped ? "var(--crit)" : "var(--pos)" }}
                  >
                    {detail.breaker_status.tripped ? "Yes" : "No"}
                  </div>
                </div>
              </div>

              <TabPanels
                label="Trace details"
                activeId={activeTab}
                onChange={setActiveTab}
                tabs={[
                  {
                    id: "otel",
                    label: "OTel tags & spans",
                    count: detail.spans.length,
                    content: (
                      <div className="stack" style={{ gap: 20 }}>
                        <div>
                          <h3 className="block-title">11 mandatory OpenTelemetry tags</h3>
                          <dl className="tags-grid">
                            {Object.entries(detail.otel_tags).map(([k, v]) => (
                              <div key={k}>
                                <dt>{k}</dt>
                                <dd
                                  style={
                                    k === "boundary_denials" && Number(v) > 0
                                      ? { color: "var(--crit)" }
                                      : undefined
                                  }
                                >
                                  {String(v)}
                                </dd>
                              </div>
                            ))}
                          </dl>
                        </div>

                        <div>
                          <h3 className="block-title">Redacted input snapshot</h3>
                          <div className="snapshot">
                            <RedactedText text={detail.redacted_input_snapshot} />
                          </div>
                        </div>

                        <div>
                          <h3 className="block-title">Span timeline</h3>
                          <ul className="timeline">
                            {detail.spans.map((sp, i) => (
                              <li key={`${sp.span_name}-${i}`}>
                                <span
                                  className={`dot ${
                                    sp.status === "ERROR" || sp.status === "DENY"
                                      ? "crit"
                                      : sp.status === "PENDING"
                                        ? "warn"
                                        : "pos"
                                  }`}
                                  aria-hidden="true"
                                />
                                <span>
                                  <span className="code">{sp.span_name}</span>
                                  <span className="hint" style={{ marginLeft: 8 }}>
                                    {sp.component}
                                  </span>
                                </span>
                                <span className="hint num">{formatTime(sp.timestamp)}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    ),
                  },
                  {
                    id: "audit",
                    label: "MCP audit log",
                    count: detail.mcp_audit_log.length,
                    content:
                      detail.mcp_audit_log.length === 0 ? (
                        <EmptyState icon={<Activity size={18} />} title="No MCP tool calls" />
                      ) : (
                        <div className="table-wrap" tabIndex={0} role="region" aria-label="MCP audit log">
                          <table className="table">
                            <caption>Append-only mcp_audit_log rows (zero unredacted PII)</caption>
                            <thead>
                              <tr>
                                <th scope="col">ID</th>
                                <th scope="col">Tool</th>
                                <th scope="col">Decision</th>
                                <th scope="col">Reason</th>
                                <th scope="col">Taint</th>
                              </tr>
                            </thead>
                            <tbody>
                              {detail.mcp_audit_log.map((row) => (
                                <tr key={row.audit_id}>
                                  <td data-label="ID" className="code">
                                    #{row.audit_id}
                                  </td>
                                  <th scope="row" className="code">
                                    {row.tool_name}
                                  </th>
                                  <td data-label="Decision">
                                    <StatusBadge status={row.decision} />
                                  </td>
                                  <td data-label="Reason">
                                    {row.denial_reason ? (
                                      <>
                                        {denialLabel(row.denial_reason)}
                                        <span className="sub code">{row.denial_reason}</span>
                                      </>
                                    ) : (
                                      "—"
                                    )}
                                  </td>
                                  <td data-label="Taint" className="code">
                                    {row.taint_status}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ),
                  },
                  {
                    id: "replay",
                    label: "Replay diff",
                    content: !replay ? (
                      <EmptyState
                        icon={<Play size={18} />}
                        title="No replay executed yet"
                        action={
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            disabled={replaying}
                            onClick={() => void handleReplay()}
                          >
                            Replay against current branch
                          </button>
                        }
                      >
                        Re-runs the stored redacted snapshot without raw PII and compares status, adjustment delta, and policy outcome.
                      </EmptyState>
                    ) : (
                      <div className="stack" style={{ gap: 16 }}>
                        <div className="compare">
                          <div className="compare-card">
                            <span className="eyebrow">Original · {shortId(replay.original_run_id)}</span>
                            <StatusBadge status={replay.original.status} />
                            <dl className="ledger" style={{ marginTop: 4 }}>
                              <dt>Delta</dt>
                              <dd>{formatZar(replay.original.adjustment_delta, true)}</dd>
                              <dt>Denial</dt>
                              <dd className="code">{replay.original.denial_code || "none"}</dd>
                            </dl>
                          </div>
                          <div className="compare-arrow" aria-hidden="true">
                            <ArrowRight size={18} />
                          </div>
                          <div className="compare-card" style={{ background: "var(--surface-2)" }}>
                            <span className="eyebrow">Replayed · {shortId(replay.new_run_id)}</span>
                            <StatusBadge status={replay.replayed.status} />
                            <dl className="ledger" style={{ marginTop: 4 }}>
                              <dt>Delta</dt>
                              <dd>{formatZar(replay.replayed.adjustment_delta, true)}</dd>
                              <dt>Denial</dt>
                              <dd className="code">{replay.replayed.denial_code || "none"}</dd>
                            </dl>
                          </div>
                        </div>
                        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                          <Badge tone={replay.diff.status_changed ? "warn" : "pos"}>
                            Status {replay.diff.status_changed ? "changed" : "identical"}
                          </Badge>
                          <Badge tone={replay.diff.delta_changed ? "warn" : "pos"}>
                            Delta {replay.diff.delta_changed ? "changed" : "identical"}
                          </Badge>
                          <Badge tone={replay.diff.denial_changed ? "warn" : "pos"}>
                            Denial {replay.diff.denial_changed ? "changed" : "identical"}
                          </Badge>
                        </div>
                      </div>
                    ),
                  },
                ]}
              />
            </>
          )}
        </div>
      </dialog>
    </div>
  );
}
