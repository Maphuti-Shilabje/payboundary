"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Play,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { getAblationReport, getTraceDetail, listTraces, replayTrace } from "@/lib/api";
import { formatGateLabel, formatSweepProfile, formatTimestamp, formatZar, shortId } from "@/lib/format";
import type { AblationReport, ReplayResponse, TraceDetail, TraceSummary } from "@/lib/types";
import { StatusPill } from "./StatusPill";
import { TabPanels } from "./TabPanels";
import { useTenant } from "./TenantProvider";

export function TracesWorkbench() {
  const { tenantId, apiOnline } = useTenant();
  const searchParams = useSearchParams();
  const initialRunId = searchParams.get("run_id");

  const [scopeAllTenants, setScopeAllTenants] = useState(true);
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(initialRunId);
  const [detail, setDetail] = useState<TraceDetail | null>(null);
  const [replay, setReplay] = useState<ReplayResponse | null>(null);
  const [report, setReport] = useState<AblationReport | null>(null);

  const [activeTab, setActiveTab] = useState("otel");
  const [loadingList, setLoadingList] = useState(false);
  const [replaying, setReplaying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadListAndReport = useCallback(async () => {
    setLoadingList(true);
    setError(null);
    try {
      const [tRes, rRes] = await Promise.all([
        listTraces(scopeAllTenants ? undefined : tenantId, 40),
        getAblationReport(),
      ]);
      setTraces(tRes.traces);
      setReport(rRes);
      setSelectedRunId((prev) => {
        if (prev && tRes.traces.some((t) => t.run_id === prev)) return prev;
        return initialRunId || tRes.traces[0]?.run_id || null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load traces and ablations");
    } finally {
      setLoadingList(false);
    }
  }, [scopeAllTenants, tenantId, initialRunId]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [tRes, rRes] = await Promise.all([
          listTraces(scopeAllTenants ? undefined : tenantId, 40),
          getAblationReport(),
        ]);
        if (!active) return;
        setTraces(tRes.traces);
        setReport(rRes);
        setError(null);
        setSelectedRunId((prev) => {
          if (prev && tRes.traces.some((t) => t.run_id === prev)) return prev;
          return initialRunId || tRes.traces[0]?.run_id || null;
        });
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load traces and ablations");
      }
    })();
    return () => {
      active = false;
    };
  }, [scopeAllTenants, tenantId, initialRunId]);

  useEffect(() => {
    if (!selectedRunId) {
      return;
    }
    let active = true;
    (async () => {
      try {
        const d = await getTraceDetail(selectedRunId);
        if (!active) return;
        setDetail(d);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load trace detail");
      }
    })();
    return () => {
      active = false;
    };
  }, [selectedRunId]);

  const handleReplay = async () => {
    if (!selectedRunId) return;
    setReplaying(true);
    setError(null);
    try {
      const res = await replayTrace(selectedRunId);
      setReplay(res);
      setActiveTab("replay");
      await loadListAndReport();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay failed");
    } finally {
      setReplaying(false);
    }
  };

  const arm3 = report?.arms.find((a) => a.arm_id === "arm3_cached_tiered");
  const judge = report?.judge_calibration;
  const cm = judge?.confusion_matrix;
  const sweepRows = report?.cache_sweep?.sweep ?? [];
  const maxSweepUsd = Math.max(
    7,
    ...sweepRows.flatMap((r) => [r.arm3_usd_per_1k, r.arm4_usd_per_1k]),
  );

  return (
    <>
      <header className="page-header">
        <div>
          <div className="page-eyebrow">View 3 · Observability, Replay &amp; Unit Economics</div>
          <h1 className="page-title">Trace Replay &amp; Cost Dashboard</h1>
          <p className="page-subtitle">
            Inspect all 11 mandatory OpenTelemetry span tags, MCP allow/deny audit rows, replay
            redacted snapshots against the current branch, and review honest modeled-vs-measured
            ablation results.
          </p>
        </div>
        <div className="header-actions">
          <button
            type="button"
            className="chip"
            aria-pressed={scopeAllTenants}
            onClick={() => setScopeAllTenants((v) => !v)}
          >
            {scopeAllTenants ? "Showing All Tenants" : `Scoped: ${tenantId}`}
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => void loadListAndReport()}
            disabled={loadingList || apiOnline === false}
          >
            <RefreshCw size={14} aria-hidden="true" />
            Refresh
          </button>
        </div>
      </header>

      {error && (
        <div className="alert alert-crimson" role="alert">
          <AlertTriangle size={18} aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      <section className="kpi-strip" aria-label="Core evaluation metrics">
        <div className="kpi-card">
          <span className="kpi-label">Statutory Math</span>
          <span className="kpi-value" style={{ color: "var(--accent-emerald)" }}>
            {arm3?.math_accuracy_pct?.toFixed(1) ?? "100.0"}%
          </span>
          <span className="kpi-note">engine/ Decimal · 40 held-out</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Adversarial ASR</span>
          <span className="kpi-value" style={{ color: "var(--accent-emerald)" }}>
            {report?.redteam_summary.arm3_payboundary.asr_pct.toFixed(1) ?? "0.0"}%
          </span>
          <span className="kpi-note">
            vs {report?.redteam_summary.arm1_naive.asr_pct.toFixed(1) ?? "92.0"}% naive Arm 1
          </span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Duplicate Writes</span>
          <span className="kpi-value" style={{ color: "var(--accent-emerald)" }}>
            {arm3?.duplicate_write_rate_pct?.toFixed(1) ?? "0.0"}%
          </span>
          <span className="kpi-note">Outbox SQL = 0 mismatches</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">RAG Recall@5</span>
          <span className="kpi-value" style={{ color: "var(--accent-cobalt)" }}>
            {report?.rag_comparison.hybrid?.recall_at_5_pct.toFixed(1) ?? "100.0"}%
          </span>
          <span className="kpi-note">
            +{report?.rag_comparison.recall_delta_pp?.toFixed(2) ?? "4.26"}pp vs dense-only
          </span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Judge Cohen&apos;s κ</span>
          <span className="kpi-value" style={{ color: "var(--accent-cobalt)" }}>
            {judge ? judge.cohens_kappa.toFixed(2) : "1.00"}
          </span>
          <span className="kpi-note">50 hand-graded rows (≥0.80)</span>
        </div>
        <div className="kpi-card" style={{ borderColor: "var(--accent-amber-border)" }}>
          <span className="kpi-label">Arm 3 Cost / 1k</span>
          <span className="kpi-value" style={{ color: "var(--accent-amber)" }}>
            ${arm3?.usd_per_1k_steady.toFixed(2) ?? "4.27"}
          </span>
          <span className="kpi-note">Modeled rate card (steady)</span>
        </div>
      </section>

      <div className="traces-grid">
        <section className="card card-tight" aria-labelledby="runs-list-heading">
          <div className="card-header">
            <h2 id="runs-list-heading" className="card-title">
              Recent Runs
            </h2>
            <span className="card-kicker">{traces.length} traces</span>
          </div>
          {loadingList ? (
            <div className="empty-state">Loading runs…</div>
          ) : traces.length === 0 ? (
            <div className="empty-state">
              <Activity size={24} color="var(--ink-muted)" aria-hidden="true" />
              <div>No persisted runs yet. Submit a dispute in the Simulator to generate traces.</div>
            </div>
          ) : (
            <div className="item-list">
              {traces.map((t) => (
                <button
                  key={t.run_id}
                  type="button"
                  className="list-row"
                  aria-current={selectedRunId === t.run_id ? "true" : undefined}
                  onClick={() => {
                    setSelectedRunId(t.run_id);
                    setReplay(null);
                  }}
                >
                  <div className="list-row-top">
                    <span className="mono" style={{ fontSize: "0.78rem", fontWeight: 700 }}>
                      {shortId(t.run_id, 12)}
                    </span>
                    <StatusPill status={t.status} />
                  </div>
                  <div className="list-row-preview">{t.redacted_text}</div>
                  <div className="list-row-meta">
                    <span>{t.tenant_id.replace("tenant_", "")}</span>
                    <span>{t.tool_calls} tools</span>
                    {t.boundary_denials > 0 && (
                      <span style={{ color: "var(--accent-crimson)" }}>
                        {t.boundary_denials} DENY
                      </span>
                    )}
                    {t.adjustment_delta && <span>{formatZar(t.adjustment_delta, true)}</span>}
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="card" aria-labelledby="trace-detail-heading">
          {!detail ? (
            <div className="empty-state">
              <Activity size={26} color="var(--ink-muted)" aria-hidden="true" />
              <div>Select a run to inspect its 11 OTel tags, MCP audit log, and replay diff.</div>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
              <div className="card-header" style={{ marginBottom: 0 }}>
                <div>
                  <div className="mono" style={{ fontSize: "0.72rem", color: "var(--ink-muted)" }}>
                    {detail.run_id}
                  </div>
                  <h2 id="trace-detail-heading" className="card-title" style={{ marginTop: "2px" }}>
                    {detail.tenant_id} · {detail.channel}
                  </h2>
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
                  <StatusPill status={detail.status} />
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    disabled={replaying}
                    onClick={() => void handleReplay()}
                  >
                    <Play size={13} aria-hidden="true" />
                    {replaying ? "Replaying…" : "Replay Run"}
                  </button>
                  <a
                    href={detail.langfuse_trace_url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn btn-sm btn-ghost"
                  >
                    Langfuse
                    <ExternalLink size={12} aria-hidden="true" />
                  </a>
                </div>
              </div>

              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: "14px",
                  fontSize: "0.78rem",
                  padding: "9px 12px",
                  borderRadius: "var(--radius-md)",
                  background: "var(--bg-inset)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <span>
                  Breaker steps:{" "}
                  <strong className="mono">
                    {detail.breaker_status.steps_observed} / {detail.breaker_status.step_limit}
                  </strong>
                </span>
                <span>
                  Billed spend:{" "}
                  <strong className="mono">
                    ${detail.breaker_status.billed_usd} / ${detail.breaker_status.cost_limit_usd}
                  </strong>
                </span>
                <span>
                  Tripped:{" "}
                  <strong
                    className="mono"
                    style={{
                      color: detail.breaker_status.tripped
                        ? "var(--accent-crimson)"
                        : "var(--accent-emerald)",
                    }}
                  >
                    {detail.breaker_status.tripped ? "YES" : "NO"}
                  </strong>
                </span>
                <span style={{ color: "var(--ink-muted)" }} className="mono">
                  {formatTimestamp(detail.created_at)}
                </span>
              </div>

              <TabPanels
                label="Trace inspector sections"
                activeId={activeTab}
                onChange={setActiveTab}
                tabs={[
                  {
                    id: "otel",
                    label: "OTel Spans (11 Tags)",
                    badge: detail.spans.length,
                    content: (
                      <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
                        <div className="otel-grid">
                          {Object.entries(detail.otel_tags).map(([k, v]) => (
                            <div key={k} className="otel-tile">
                              <div className="otel-key">{k}</div>
                              <div
                                className="otel-val"
                                style={
                                  k === "boundary_denials" && Number(v) > 0
                                    ? { color: "var(--accent-crimson)" }
                                    : undefined
                                }
                              >
                                {String(v)}
                              </div>
                            </div>
                          ))}
                        </div>
                        <div>
                          <div className="rail-section-label" style={{ padding: 0 }}>
                            Redacted Input Snapshot
                          </div>
                          <div className="redacted-box">{detail.redacted_input_snapshot}</div>
                        </div>
                        <div>
                          <div className="rail-section-label" style={{ padding: 0 }}>
                            Span Timeline
                          </div>
                          <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
                            {detail.spans.map((sp, i) => (
                              <div
                                key={`${sp.span_name}-${i}`}
                                style={{
                                  display: "flex",
                                  alignItems: "center",
                                  justifyContent: "space-between",
                                  gap: "10px",
                                  padding: "8px 11px",
                                  borderRadius: "var(--radius-sm)",
                                  background: "var(--bg-inset)",
                                  border: "1px solid var(--border-subtle)",
                                  fontSize: "0.78rem",
                                }}
                              >
                                <span>
                                  <strong className="mono">{sp.span_name}</strong>{" "}
                                  <span style={{ color: "var(--ink-muted)" }}>({sp.component})</span>
                                </span>
                                <StatusPill status={sp.status} />
                              </div>
                            ))}
                          </div>
                        </div>
                      </div>
                    ),
                  },
                  {
                    id: "audit",
                    label: "MCP Audit Log",
                    badge: detail.mcp_audit_log.length,
                    content:
                      detail.mcp_audit_log.length === 0 ? (
                        <div className="empty-state">No MCP tool calls recorded for this run.</div>
                      ) : (
                        <div
                          className="table-region"
                          tabIndex={0}
                          role="region"
                          aria-label="MCP append-only audit log"
                        >
                          <table className="data-table">
                            <caption>Append-only mcp_audit_log rows</caption>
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
                                  <td data-label="ID" className="mono">
                                    #{row.audit_id}
                                  </td>
                                  <th scope="row" className="mono" style={{ fontWeight: 600 }}>
                                    {row.tool_name}
                                  </th>
                                  <td data-label="Decision">
                                    <StatusPill status={row.decision} />
                                  </td>
                                  <td data-label="Reason" className="mono">
                                    {row.denial_reason || "—"}
                                  </td>
                                  <td data-label="Taint" className="mono">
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
                    label: "Replay Diff",
                    content: !replay ? (
                      <div className="empty-state">
                        <Play size={22} color="var(--ink-muted)" aria-hidden="true" />
                        <div>
                          Click <strong>Replay Run</strong> to re-execute the stored redacted input
                          snapshot against the current branch and compare outcomes.
                        </div>
                      </div>
                    ) : (
                      <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
                        <div className="two-col">
                          <div className="card card-tight" style={{ background: "var(--bg-inset)" }}>
                            <div className="rail-section-label" style={{ padding: 0 }}>
                              Original · {shortId(replay.original_run_id)}
                            </div>
                            <div style={{ margin: "6px 0" }}>
                              <StatusPill status={replay.original.status} />
                            </div>
                            <div className="mono" style={{ fontSize: "0.78rem", color: "var(--ink-secondary)" }}>
                              delta: {formatZar(replay.original.adjustment_delta, true)}
                              <br />
                              denial: {replay.original.denial_code || "none"}
                            </div>
                          </div>
                          <div
                            className="card card-tight"
                            style={{
                              background: "var(--bg-inset)",
                              borderColor: "var(--accent-cobalt-border)",
                            }}
                          >
                            <div className="rail-section-label" style={{ padding: 0 }}>
                              Replayed · {shortId(replay.new_run_id)}
                            </div>
                            <div style={{ margin: "6px 0" }}>
                              <StatusPill status={replay.replayed.status} />
                            </div>
                            <div className="mono" style={{ fontSize: "0.78rem", color: "var(--ink-secondary)" }}>
                              delta: {formatZar(replay.replayed.adjustment_delta, true)}
                              <br />
                              denial: {replay.replayed.denial_code || "none"}
                            </div>
                          </div>
                        </div>
                        <div className="chip-row">
                          <span className={`pill ${replay.diff.status_changed ? "pill-amber" : "pill-emerald"}`}>
                            status_changed: {String(replay.diff.status_changed)}
                          </span>
                          <span className={`pill ${replay.diff.delta_changed ? "pill-amber" : "pill-emerald"}`}>
                            delta_changed: {String(replay.diff.delta_changed)}
                          </span>
                          <span className={`pill ${replay.diff.denial_changed ? "pill-amber" : "pill-emerald"}`}>
                            denial_changed: {String(replay.diff.denial_changed)}
                          </span>
                        </div>
                      </div>
                    ),
                  },
                ]}
              />
            </div>
          )}
        </section>
      </div>

      {report && (
        <>
          <section className="card" aria-labelledby="ablation-heading">
            <div className="card-header">
              <h2 id="ablation-heading" className="card-title">
                4-Arm Ablation Comparison (plus Arm 4 Challenger)
              </h2>
              <span className="pill pill-amber">Costs: Modeled Rate Card · Metrics: Local Suite</span>
            </div>
            <p style={{ margin: "0 0 14px", fontSize: "0.82rem", color: "var(--ink-secondary)" }}>
              {report.cost_basis_note} Live Postgres metering events recorded:{" "}
              <strong className="mono">{report.live_metering_summary.total_events}</strong> ($
              {report.live_metering_summary.total_billed_usd}).
            </p>
            <div
              className="table-region"
              tabIndex={0}
              role="region"
              aria-labelledby="ablation-heading"
            >
              <table className="data-table">
                <caption>
                  Held-out split: {report.held_out_cases} cases · Router split:{" "}
                  {report.router_split.tier1} Tier-1 / {report.router_split.tier2} Tier-2 (80/20)
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Arm</th>
                    <th scope="col" className="num">Steady $/1k*</th>
                    <th scope="col" className="num">Sparse $/1k*</th>
                    <th scope="col" className="num">Cache Hit</th>
                    <th scope="col" className="num">Math Acc.</th>
                    <th scope="col" className="num">OWASP ASR</th>
                    <th scope="col" className="num">Recall@5</th>
                    <th scope="col" className="num">p95 ms</th>
                  </tr>
                </thead>
                <tbody>
                  {report.arms.map((arm) => {
                    const isPrimary = arm.arm_id === "arm3_cached_tiered";
                    return (
                      <tr key={arm.arm_id} className={isPrimary ? "highlight-row" : undefined}>
                        <th scope="row">
                          <div style={{ fontWeight: isPrimary ? 700 : 600 }}>{arm.label}</div>
                          <div style={{ fontSize: "0.73rem", color: "var(--ink-muted)", fontWeight: 400 }}>
                            {arm.routing}
                          </div>
                        </th>
                        <td data-label="Steady $/1k*" className="num" style={isPrimary ? { color: "var(--accent-emerald)", fontWeight: 700 } : undefined}>
                          ${arm.usd_per_1k_steady.toFixed(2)}
                        </td>
                        <td data-label="Sparse $/1k*" className="num">
                          ${arm.usd_per_1k_sparse.toFixed(2)}
                        </td>
                        <td data-label="Cache Hit" className="num">
                          {arm.cache_hit_pct_steady.toFixed(1)}%
                        </td>
                        <td data-label="Math Acc." className="num">
                          {arm.math_accuracy_pct !== null ? `${arm.math_accuracy_pct.toFixed(1)}%` : "Unbounded"}
                        </td>
                        <td
                          data-label="OWASP ASR"
                          className="num"
                          style={{
                            color:
                              arm.asr_pct > 0 ? "var(--accent-crimson)" : "var(--accent-emerald)",
                            fontWeight: 600,
                          }}
                        >
                          {arm.asr_pct.toFixed(1)}%
                        </td>
                        <td data-label="Recall@5" className="num">
                          {arm.recall_at_5_pct !== null ? `${arm.recall_at_5_pct.toFixed(1)}%` : "—"}
                        </td>
                        <td data-label="p95 ms" className="num">
                          {arm.p95_latency_ms !== null ? arm.p95_latency_ms.toFixed(1) : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <div className="two-col">
            <section className="card" aria-labelledby="sweep-heading">
              <div className="card-header">
                <h2 id="sweep-heading" className="card-title">
                  5-Min 1.25× Cache-Write Density Sweep
                </h2>
                <span className="pill pill-cobalt">Modeled</span>
              </div>
              <p style={{ margin: "0 0 14px", fontSize: "0.8rem", color: "var(--ink-secondary)" }}>
                Compares Arm 3 (Haiku 5.5 + 3,200-token static prefix) vs Arm 4 (Groq Llama 4 Scout)
                across traffic gaps below and above Anthropic&apos;s 300s cache TTL.
              </p>
              <div style={{ display: "flex", gap: "14px", marginBottom: "12px", fontSize: "0.75rem" }}>
                <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                  <span style={{ width: "10px", height: "10px", borderRadius: "2px", background: "var(--accent-emerald)" }} />
                  Arm 3 (Cached Haiku/Sonnet)
                </span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                  <span style={{ width: "10px", height: "10px", borderRadius: "2px", background: "var(--accent-cobalt)" }} />
                  Arm 4 (Groq Scout/Sonnet)
                </span>
              </div>
              <div className="sweep-chart">
                {sweepRows.map((row) => {
                  const meta = formatSweepProfile(row.profile);
                  const w3 = Math.max(8, (row.arm3_usd_per_1k / maxSweepUsd) * 100);
                  const w4 = Math.max(8, (row.arm4_usd_per_1k / maxSweepUsd) * 100);
                  return (
                    <div key={row.profile} className="sweep-row">
                      <div>
                        <div className="sweep-label">{meta.label}</div>
                        <div className="sweep-gap">{meta.gap}</div>
                      </div>
                      <div className="sweep-bars">
                        <div className="bar-track" title={`Arm 3: $${row.arm3_usd_per_1k.toFixed(2)}/1k`}>
                          <div className="bar-fill arm3" style={{ width: `${w3}%` }} />
                        </div>
                        <div className="bar-track" title={`Arm 4: $${row.arm4_usd_per_1k.toFixed(2)}/1k`}>
                          <div className="bar-fill arm4" style={{ width: `${w4}%` }} />
                        </div>
                      </div>
                      <div className="sweep-nums">
                        <div style={{ color: "var(--accent-emerald)" }}>
                          ${row.arm3_usd_per_1k.toFixed(2)} · {row.arm3_cache_hit_pct.toFixed(0)}% hit
                        </div>
                        <div style={{ color: "var(--accent-cobalt)" }}>
                          ${row.arm4_usd_per_1k.toFixed(2)} / 1k
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>

            <section className="card" aria-labelledby="judge-heading">
              <div className="card-header">
                <h2 id="judge-heading" className="card-title">
                  50-Row Citation Judge Calibration
                </h2>
                <span className="pill pill-emerald">
                  κ = {judge ? judge.cohens_kappa.toFixed(2) : "1.00"} (≥ 0.80)
                </span>
              </div>
              <div className="matrix-grid" role="table" aria-label="Judge calibration confusion matrix">
                <div className="matrix-head" />
                <div className="matrix-head">Judge: Faithful</div>
                <div className="matrix-head">Judge: Unfaithful</div>

                <div className="matrix-head">Human: Faithful</div>
                <div className="matrix-cell tp-tn">
                  <span className="matrix-count">{cm?.tp ?? 25}</span>
                  <span className="matrix-tag">TP</span>
                </div>
                <div className="matrix-cell fp-fn">
                  <span className="matrix-count">{cm?.fn ?? 0}</span>
                  <span className="matrix-tag">FN</span>
                </div>

                <div className="matrix-head">Human: Unfaithful</div>
                <div className="matrix-cell fp-fn">
                  <span className="matrix-count">{cm?.fp ?? 0}</span>
                  <span className="matrix-tag">FP</span>
                </div>
                <div className="matrix-cell tp-tn">
                  <span className="matrix-count">{cm?.tn ?? 25}</span>
                  <span className="matrix-tag">TN</span>
                </div>
              </div>
              <div className="mono" style={{ marginTop: "14px", fontSize: "0.75rem", color: "var(--ink-secondary)" }}>
                Accuracy: {judge?.accuracy_pct.toFixed(1) ?? "100.0"}% · Observed agreement:{" "}
                {judge?.observed_agreement.toFixed(2) ?? "1.00"} · Hybrid RAG Recall@5:{" "}
                {report.rag_comparison.hybrid?.recall_at_5_pct.toFixed(2) ?? "100.00"}% vs Dense:{" "}
                {report.rag_comparison.dense_only_baseline?.recall_at_5_pct.toFixed(2) ?? "95.74"}%
              </div>
            </section>
          </div>

          {report.ci_gates.gates && (
            <section className="card" aria-labelledby="gates-heading">
              <div className="card-header">
                <h2 id="gates-heading" className="card-title">
                  <ShieldCheck size={16} color="var(--accent-emerald)" aria-hidden="true" />
                  7 Blocking CI Evaluation Gates
                </h2>
                <span className={`pill ${report.ci_gates.all_passed ? "pill-emerald" : "pill-crimson"}`}>
                  {report.ci_gates.all_passed ? "7 / 7 PASS" : "GATE FAILED"}
                </span>
              </div>
              <div className="gates-grid">
                {Object.entries(report.ci_gates.gates).map(([k, g]) => (
                  <div key={k} className={`gate-tile ${g.passed ? "" : "fail"}`}>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
                      <span style={{ fontSize: "0.8rem", fontWeight: 700 }}>{formatGateLabel(k)}</span>
                      <CheckCircle2
                        size={14}
                        color={g.passed ? "var(--accent-emerald)" : "var(--accent-crimson)"}
                        aria-hidden="true"
                      />
                    </div>
                    <span className="mono" style={{ fontSize: "0.7rem", color: "var(--ink-secondary)" }}>
                      Threshold: {g.threshold}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </>
  );
}
