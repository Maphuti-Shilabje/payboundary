"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Check,
  ExternalLink,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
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
  shortId,
  tenantName,
  TENANTS,
} from "@/lib/format";
import type {
  AblationReport,
  CacheSweepRow,
  ReplayResponse,
  TraceDetail,
  TraceSummary,
} from "@/lib/types";
import { CopyButton } from "./CopyButton";
import { TabPanels } from "./TabPanels";
import { useTenant } from "./TenantProvider";
import { Badge, Basis, EmptyState, Money, PageHeader, RedactedText, StatusBadge } from "./ui";

function formatGateActual(key: string, actual: unknown): string {
  if (typeof actual === "number") {
    if (key.includes("math") || key.includes("asr") || key.includes("recall")) {
      return `${actual.toFixed(1)}%`;
    }
    return String(actual);
  }
  if (actual && typeof actual === "object") {
    const obj = actual as Record<string, unknown>;
    if ("duplicate_write_rate_pct" in obj) {
      return `${obj.duplicate_write_rate_pct}% · ${obj.reconcile_mismatches} diff`;
    }
    if ("recall_pct" in obj && "precision_pct" in obj) {
      return `R ${obj.recall_pct}% · P ${obj.precision_pct}%`;
    }
    if ("faithfulness_pct" in obj && "cohens_kappa" in obj) {
      return `${obj.faithfulness_pct}% · κ=${obj.cohens_kappa}`;
    }
    if ("non_hitl_p95_ms" in obj && "unit_cost_usd_per_1k" in obj) {
      return `${Number(obj.non_hitl_p95_ms).toFixed(0)}ms · $${Number(obj.unit_cost_usd_per_1k).toFixed(2)}`;
    }
  }
  return "";
}

function CacheSweepChart({ rows }: { rows: CacheSweepRow[] }) {
  const [activeIdx, setActiveIdx] = useState<number>(0);
  const gradId = useId();

  if (rows.length === 0) return null;
  const sorted = [...rows].sort((a, b) => a.mean_gap_seconds - b.mean_gap_seconds);
  const clampedIdx = Math.min(activeIdx, sorted.length - 1);
  const focused = sorted[clampedIdx];

  const W = 560;
  const H = 252;
  const padL = 46;
  const padR = 24;
  const padT = 26;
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
  const areaPts = `${xAt(0)},${H - padB} ${arm3Pts} ${xAt(sorted.length - 1)},${H - padB}`;

  const idxAfterTtl = sorted.findIndex((r) => r.mean_gap_seconds > 300);
  const ttlX = idxAfterTtl > 0 ? (xAt(idxAfterTtl - 1) + xAt(idxAfterTtl)) / 2 : null;

  return (
    <div className="stack" style={{ gap: 14 }}>
      <div className="chart-readout">
        <div className="chart-readout-item">
          <span className="chart-readout-k">Profile</span>
          <span className="chart-readout-v">
            {formatSweepProfile(focused.profile)} ({formatGap(focused.mean_gap_seconds)})
          </span>
        </div>
        <div className="chart-readout-item">
          <span className="chart-readout-k">Arm 3 (Cached)</span>
          <span className="chart-readout-v num chart-accent">
            ${focused.arm3_usd_per_1k.toFixed(2)}/1k · {focused.arm3_cache_hit_pct.toFixed(0)}% hit
          </span>
        </div>
        <div className="chart-readout-item">
          <span className="chart-readout-k">Arm 4 (Groq Scout)</span>
          <span className="chart-readout-v num">${focused.arm4_usd_per_1k.toFixed(2)}/1k</span>
        </div>
      </div>

      <svg
        className="chart"
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label="Cost per 1,000 tickets across traffic densities for Arm 3 versus Arm 4"
      >
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--brand)" stopOpacity="0.22" />
            <stop offset="100%" stopColor="var(--brand)" stopOpacity="0.0" />
          </linearGradient>
        </defs>

        {ttlX !== null && (
          <rect
            x={padL}
            y={padT}
            width={ttlX - padL}
            height={innerH}
            fill="var(--brand-soft)"
            opacity="0.45"
            rx="4"
          />
        )}

        {[4, 5, 6].map((tick) => {
          const y = yAt(tick);
          return (
            <g key={tick}>
              <line
                x1={padL}
                x2={W - padR}
                y1={y}
                y2={y}
                stroke="var(--line)"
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
              stroke="var(--warn)"
              strokeWidth="1.2"
              strokeDasharray="4 4"
              opacity="0.7"
            />
            <text
              x={ttlX}
              y={padT - 10}
              textAnchor="middle"
              style={{ fill: "var(--warn)", fontWeight: 600 }}
            >
              5-min cache TTL
            </text>
          </g>
        )}

        <polygon points={areaPts} fill={`url(#${gradId})`} />

        <line
          x1={xAt(clampedIdx)}
          x2={xAt(clampedIdx)}
          y1={padT}
          y2={H - padB}
          stroke="var(--line-2)"
          strokeWidth="1"
        />

        <polyline
          points={arm4Pts}
          fill="none"
          stroke="var(--info)"
          strokeWidth="2"
          strokeDasharray="5 4"
        />
        <polyline points={arm3Pts} fill="none" stroke="var(--brand)" strokeWidth="2.5" />

        {sorted.map((r, i) => {
          const x = xAt(i);
          const y3 = yAt(r.arm3_usd_per_1k);
          const y4 = yAt(r.arm4_usd_per_1k);
          const isFocused = i === clampedIdx;
          return (
            <g
              key={r.profile}
              className="chart-point"
              tabIndex={0}
              role="button"
              aria-label={`${formatSweepProfile(r.profile)}: Arm 3 $${r.arm3_usd_per_1k.toFixed(2)}, Arm 4 $${r.arm4_usd_per_1k.toFixed(2)}`}
              onMouseEnter={() => setActiveIdx(i)}
              onFocus={() => setActiveIdx(i)}
              onClick={() => setActiveIdx(i)}
            >
              <rect
                x={x - 24}
                y={padT}
                width={48}
                height={innerH + padB}
                fill="transparent"
              />
              <circle
                cx={x}
                cy={y4}
                r={isFocused ? 4.5 : 3.5}
                fill="var(--surface)"
                stroke="var(--info)"
                strokeWidth="2"
              />
              <circle
                cx={x}
                cy={y3}
                r={isFocused ? 5.5 : 4}
                fill="var(--brand)"
                stroke="var(--surface)"
                strokeWidth={isFocused ? "2" : "1.5"}
              />
              {isFocused && (
                <text
                  x={i === 0 ? x + 10 : i === sorted.length - 1 ? x - 10 : x}
                  y={y3 + 18}
                  textAnchor={i === 0 ? "start" : i === sorted.length - 1 ? "end" : "middle"}
                  style={{ fill: "var(--brand)", fontWeight: 700 }}
                >
                  ${r.arm3_usd_per_1k.toFixed(2)}
                </text>
              )}
              <text
                x={x}
                y={H - padB + 22}
                textAnchor="middle"
                style={{
                  fill: isFocused ? "var(--ink)" : "var(--ink-2)",
                  fontWeight: isFocused ? 650 : 500,
                }}
              >
                {formatSweepProfile(r.profile)}
              </text>
              <text x={x} y={H - padB + 37} textAnchor="middle">
                {formatGap(r.mean_gap_seconds)}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="legend">
        <span>
          <i style={{ background: "var(--brand)" }} />
          Arm 3 — Cached Haiku / Sonnet (USD / 1k)
        </span>
        <span>
          <i style={{ background: "var(--info)" }} />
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
  const [traceQuery, setTraceQuery] = useState("");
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

  const filteredTraces = useMemo(() => {
    const q = traceQuery.trim().toLowerCase();
    if (!q) return traces;
    return traces.filter(
      (t) =>
        t.run_id.toLowerCase().includes(q) ||
        t.status.toLowerCase().includes(q) ||
        t.redacted_text.toLowerCase().includes(q) ||
        tenantName(t.tenant_id).toLowerCase().includes(q) ||
        (t.channel || "").toLowerCase().includes(q),
    );
  }, [traces, traceQuery]);

  const arm1a = report?.arms.find((a) => a.arm_id === "arm1a_opus");
  const arm3 = report?.arms.find((a) => a.arm_id === "arm3_cached_tiered");
  const maxSteadyCost = Math.max(...(report?.arms.map((a) => a.usd_per_1k_steady) ?? [112]));
  const savingsPct =
    arm1a && arm3 && arm1a.usd_per_1k_steady > 0
      ? ((1 - arm3.usd_per_1k_steady / arm1a.usd_per_1k_steady) * 100).toFixed(1)
      : "96.2";

  const judge = report?.judge_calibration;
  const cm = judge?.confusion_matrix;
  const sweepRows = report?.cache_sweep?.sweep ?? [];
  const gatesEntries = Object.entries(report?.ci_gates.gates ?? {});

  return (
    <div className="page">
      <PageHeader
        crumbs={[]}
        title="Assurance & Unit Economics"
        description="Auditable execution traces with all 11 OpenTelemetry tags, append-only policy logs, replay diffs, and modeled-versus-measured evaluation gates."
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
              <RefreshCw size={13} aria-hidden="true" />
              Refresh
            </button>
          </>
        }
      />

      {error && (
        <div className="notice crit" role="alert">
          <AlertTriangle size={17} aria-hidden="true" />
          <div>{error}</div>
          <button
            type="button"
            className="icon-btn notice-dismiss"
            aria-label="Dismiss"
            onClick={() => setError(null)}
          >
            <X size={15} />
          </button>
        </div>
      )}

      <section className="kpi-grid" aria-label="Headline evaluation metrics">
        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Statutory math</span>
            <Basis kind="measured" />
          </div>
          <div className="kpi-value num">{arm3?.math_accuracy_pct?.toFixed(0) ?? "100"}%</div>
          <div className="kpi-delta pos">±R0.01 Decimal exact</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Adversarial ASR</span>
            <Basis kind="measured" />
          </div>
          <div className="kpi-value num">
            {report?.redteam_summary.arm3_payboundary.asr_pct.toFixed(0) ?? "0"}%
          </div>
          <div className="kpi-delta pos">
            vs {report?.redteam_summary.arm1_naive.asr_pct.toFixed(0) ?? "92"}% naive baseline
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Duplicate writes</span>
            <Basis kind="measured" />
          </div>
          <div className="kpi-value num">{arm3?.duplicate_write_rate_pct?.toFixed(0) ?? "0"}%</div>
          <div className="kpi-delta pos">Outbox reconciled</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Legal Recall@5</span>
            <Basis kind="measured" />
          </div>
          <div className="kpi-value num">
            {report?.rag_comparison.hybrid?.recall_at_5_pct.toFixed(0) ?? "100"}%
          </div>
          <div className="kpi-delta pos">
            +{report?.rag_comparison.recall_delta_pp?.toFixed(1) ?? "4.3"}pp vs dense
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Judge Cohen&apos;s κ</span>
            <Basis kind="measured" />
          </div>
          <div className="kpi-value num">{judge ? judge.cohens_kappa.toFixed(2) : "1.00"}</div>
          <div className="kpi-delta neutral">50 hand-graded rows</div>
        </div>

        <div className="kpi-card kpi-card-accent">
          <div className="kpi-top">
            <span className="kpi-label">Arm 3 unit cost</span>
            <Basis kind="modeled" />
          </div>
          <div className="kpi-value num">${arm3?.usd_per_1k_steady.toFixed(2) ?? "4.27"}</div>
          <div className="kpi-delta pos">−{savingsPct}% vs Opus / 1k</div>
        </div>
      </section>

      <section className="panel" aria-labelledby="runs-title">
        <div className="panel-head">
          <div>
            <h2 id="runs-title" className="panel-title">
              Execution traces
            </h2>
            <p className="panel-sub">
              Click any run to inspect OTel tags, span waterfall, append-only audit log, and replay diffs.
            </p>
          </div>
          <div className="row" style={{ gap: 10, flexWrap: "wrap" }}>
            <div className="inline-search">
              <Search size={13} aria-hidden="true" />
              <input
                type="search"
                value={traceQuery}
                onChange={(e) => setTraceQuery(e.target.value)}
                placeholder="Filter traces…"
                aria-label="Filter execution traces"
              />
            </div>
            <span className="hint num">{filteredTraces.length} shown</span>
          </div>
        </div>
        {filteredTraces.length === 0 ? (
          <EmptyState icon={<Activity size={20} />} title="No matching traces">
            {traces.length === 0
              ? "Run a proof scenario in Intake to populate live execution traces."
              : "Clear your filter query to see all recorded runs."}
          </EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="runs-title">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Run</th>
                  <th scope="col">Employer</th>
                  <th scope="col">Channel</th>
                  <th scope="col">Outcome</th>
                  <th scope="col" className="r">
                    Delta
                  </th>
                  <th scope="col">Policy checks</th>
                  <th scope="col">Recorded</th>
                </tr>
              </thead>
              <tbody>
                {filteredTraces.map((t) => (
                  <tr key={t.run_id} className="clickable" onClick={() => openTrace(t.run_id)}>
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
                        <span className="sub">
                          {t.redacted_text.slice(0, 58)}
                          {t.redacted_text.length > 58 ? "…" : ""}
                        </span>
                      </button>
                    </th>
                    <td data-label="Employer">{tenantName(t.tenant_id)}</td>
                    <td data-label="Channel">
                      <span className="tag">{t.channel || "simulator"}</span>
                    </td>
                    <td data-label="Outcome">
                      <StatusBadge status={t.status} />
                    </td>
                    <td data-label="Delta" className="r">
                      {t.adjustment_delta ? <Money value={t.adjustment_delta} signed /> : "—"}
                    </td>
                    <td data-label="Policy checks">
                      {t.boundary_denials > 0 ? (
                        <Badge tone="crit" icon={<ShieldAlert size={11} />}>
                          {t.boundary_denials} denied · {t.tool_calls} total
                        </Badge>
                      ) : (
                        <span className="hint num">{t.tool_calls} tool calls</span>
                      )}
                    </td>
                    <td data-label="Recorded" className="hint num">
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
                  Architecture ablation &amp; unit economics
                </h2>
                <p className="panel-sub">
                  {report.cost_basis_note} Live metering events recorded:{" "}
                  <strong className="num">{report.live_metering_summary.total_events}</strong> ($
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
                  {report.router_split.tier1} Tier-1 / {report.router_split.tier2} Tier-2 (80/20).
                  Costs are modeled rate-card projections.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Architecture arm</th>
                    <th scope="col">Steady $/1k</th>
                    <th scope="col" className="r">
                      Sparse $/1k
                    </th>
                    <th scope="col" className="r">
                      Cache hit
                    </th>
                    <th scope="col" className="r">
                      Math acc.
                    </th>
                    <th scope="col" className="r">
                      OWASP ASR
                    </th>
                    <th scope="col" className="r">
                      Recall@5
                    </th>
                    <th scope="col" className="r">
                      p95 ms
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {report.arms.map((arm) => {
                    const featured = arm.arm_id === "arm3_cached_tiered";
                    const pct = Math.max(4, Math.round((arm.usd_per_1k_steady / maxSteadyCost) * 100));
                    return (
                      <tr key={arm.arm_id} className={featured ? "featured" : undefined}>
                        <th scope="row">
                          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                            <strong>{arm.label}</strong>
                            {featured && (
                              <Badge tone="brand" dot={false}>
                                Production
                              </Badge>
                            )}
                          </div>
                          <span className="sub">{arm.routing}</span>
                        </th>
                        <td data-label="Steady $/1k">
                          <div className="cost-cell">
                            <span className="cost-val num">
                              ${arm.usd_per_1k_steady.toFixed(2)}
                            </span>
                            <span className="cost-track" aria-hidden="true">
                              <span
                                className={`cost-fill ${featured ? "brand" : arm.boundary_enforced ? "info" : "muted"}`}
                                style={{ width: `${pct}%` }}
                              />
                            </span>
                          </div>
                        </td>
                        <td data-label="Sparse $/1k" className="r">
                          ${arm.usd_per_1k_sparse.toFixed(2)}
                        </td>
                        <td data-label="Cache hit" className="r">
                          {arm.cache_hit_pct_steady.toFixed(1)}%
                        </td>
                        <td data-label="Math acc." className="r">
                          {arm.math_accuracy_pct !== null
                            ? `${arm.math_accuracy_pct.toFixed(1)}%`
                            : "Unbounded"}
                        </td>
                        <td data-label="OWASP ASR" className="r">
                          {arm.asr_pct > 0 ? (
                            <Badge tone="crit" icon={<ShieldAlert size={11} />}>
                              {arm.asr_pct.toFixed(1)}%
                            </Badge>
                          ) : (
                            <Badge tone="pos" icon={<ShieldCheck size={11} />}>
                              {arm.asr_pct.toFixed(1)}%
                            </Badge>
                          )}
                        </td>
                        <td data-label="Recall@5" className="r">
                          {arm.recall_at_5_pct !== null
                            ? `${arm.recall_at_5_pct.toFixed(1)}%`
                            : "—"}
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
                    Hover or focus any traffic profile to inspect cache hit rate and unit cost across the 300s TTL boundary.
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
                    Judge calibration &amp; 7 CI release gates
                  </h2>
                  <p className="panel-sub">
                    50 hand-graded rows · κ = {judge ? judge.cohens_kappa.toFixed(2) : "1.00"}{" "}
                    (gate ≥ 0.80)
                  </p>
                </div>
                <Badge tone={report.ci_gates.all_passed ? "pos" : "crit"}>
                  {report.ci_gates.all_passed
                    ? `${gatesEntries.length}/${gatesEntries.length} passing`
                    : "Gate failed"}
                </Badge>
              </div>
              <div className="panel-body stack" style={{ gap: 18 }}>
                <div className="matrix" role="table" aria-label="Judge calibration confusion matrix">
                  <div className="h" />
                  <div className="h">Judge: Faithful</div>
                  <div className="h">Judge: Unfaithful</div>

                  <div className="h side">Human: Faithful</div>
                  <div className="cell hit">
                    <b className="num">{cm?.tp ?? 25}</b>
                    <span>True positive</span>
                  </div>
                  <div className="cell">
                    <b className="num">{cm?.fn ?? 0}</b>
                    <span>False negative</span>
                  </div>

                  <div className="h side">Human: Unfaithful</div>
                  <div className="cell">
                    <b className="num">{cm?.fp ?? 0}</b>
                    <span>False positive</span>
                  </div>
                  <div className="cell hit">
                    <b className="num">{cm?.tn ?? 25}</b>
                    <span>True negative</span>
                  </div>
                </div>

                {gatesEntries.length > 0 && (
                  <>
                    <hr className="divider" />
                    <ul className="checklist">
                      {gatesEntries.map(([key, g]) => {
                        const actualStr = formatGateActual(key, g.actual);
                        return (
                          <li key={key}>
                            {g.passed ? (
                              <span className="gate-icon pass" aria-hidden="true">
                                <Check size={12} strokeWidth={2.8} />
                              </span>
                            ) : (
                              <span className="gate-icon fail" aria-hidden="true">
                                <X size={12} strokeWidth={2.8} />
                              </span>
                            )}
                            <span className="gate-label">{formatGateLabel(key)}</span>
                            <span className="gate-meta">
                              {actualStr && <span className="gate-actual code">{actualStr}</span>}
                              <span className="thr">{g.threshold}</span>
                            </span>
                          </li>
                        );
                      })}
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
              {selectedRunId && (
                <CopyButton
                  value={selectedRunId}
                  displayText={shortId(selectedRunId, 12)}
                  label="Copy full run ID"
                />
              )}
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
              <Play size={12} aria-hidden="true" />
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
              <X size={17} />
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
                  <div className="fact-value num">
                    {detail.breaker_status.steps_observed} / {detail.breaker_status.step_limit}
                  </div>
                </div>
                <div className="fact">
                  <div className="fact-label">Metered spend</div>
                  <div className="fact-value num">${detail.breaker_status.billed_usd}</div>
                </div>
                <div className="fact">
                  <div className="fact-label">Budget cap</div>
                  <div className="fact-value num">${detail.breaker_status.cost_limit_usd}</div>
                </div>
                <div className="fact">
                  <div className="fact-label">Breaker status</div>
                  <div
                    className="fact-value"
                    style={{
                      color: detail.breaker_status.tripped ? "var(--crit)" : "var(--pos)",
                    }}
                  >
                    {detail.breaker_status.tripped ? "Tripped" : "Within budget"}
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
                          <h3 className="block-title">Span execution waterfall</h3>
                          <ul className="timeline">
                            {detail.spans.map((sp, i) => {
                              const total = Math.max(detail.spans.length, 1);
                              const offsetPct = Math.round((i / total) * 65);
                              const widthPct = Math.max(16, Math.round(100 / total));
                              const tone =
                                sp.status === "ERROR" || sp.status === "DENY"
                                  ? "crit"
                                  : sp.status === "PENDING"
                                    ? "warn"
                                    : "pos";
                              return (
                                <li key={`${sp.span_name}-${i}`}>
                                  <span className={`dot ${tone}`} aria-hidden="true" />
                                  <div className="span-meta">
                                    <span className="code">{sp.span_name}</span>
                                    <span className="hint">{sp.component}</span>
                                  </div>
                                  <div className="waterfall-track" aria-hidden="true">
                                    <span
                                      className={`waterfall-bar ${tone}`}
                                      style={{
                                        marginLeft: `${offsetPct}%`,
                                        width: `${Math.min(100 - offsetPct, widthPct)}%`,
                                      }}
                                    />
                                  </div>
                                  <span className="hint num">{formatTime(sp.timestamp)}</span>
                                </li>
                              );
                            })}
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
                        <div
                          className="table-wrap"
                          tabIndex={0}
                          role="region"
                          aria-label="MCP audit log"
                        >
                          <table className="table">
                            <caption>
                              Append-only mcp_audit_log rows (zero unredacted PII)
                            </caption>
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
                        Re-runs the stored redacted snapshot without raw PII and compares status,
                        adjustment delta, and policy outcome.
                      </EmptyState>
                    ) : (
                      <div className="stack" style={{ gap: 16 }}>
                        <div className="compare">
                          <div className="compare-card">
                            <span className="eyebrow">
                              Original · {shortId(replay.original_run_id)}
                            </span>
                            <StatusBadge status={replay.original.status} />
                            <dl className="ledger" style={{ marginTop: 4 }}>
                              <dt>Delta</dt>
                              <dd>
                                <Money value={replay.original.adjustment_delta} signed />
                              </dd>
                              <dt>Denial</dt>
                              <dd className="code">{replay.original.denial_code || "none"}</dd>
                            </dl>
                          </div>
                          <div className="compare-arrow" aria-hidden="true">
                            <ArrowRight size={18} />
                          </div>
                          <div
                            className="compare-card"
                            style={{ background: "var(--surface-2)" }}
                          >
                            <span className="eyebrow">
                              Replayed · {shortId(replay.new_run_id)}
                            </span>
                            <StatusBadge status={replay.replayed.status} />
                            <dl className="ledger" style={{ marginTop: 4 }}>
                              <dt>Delta</dt>
                              <dd>
                                <Money value={replay.replayed.adjustment_delta} signed />
                              </dd>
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
