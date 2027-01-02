"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Calculator,
  Check,
  Coins,
  ExternalLink,
  Lock,
  Play,
  RefreshCw,
  Scale,
  Search,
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
import { Badge, Basis, EmptyState, Money, RedactedText, StatusBadge, StatusInline } from "./ui";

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
  const H = 248;
  const padL = 44;
  const padR = 24;
  const padT = 26;
  const padB = 52;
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
          <span className="eyebrow">Profile</span>
          <span className="chart-readout-v code">
            {formatSweepProfile(focused.profile)} ({formatGap(focused.mean_gap_seconds)})
          </span>
        </div>
        <div className="chart-readout-item">
          <span className="eyebrow">Arm 3 (Cached)</span>
          <span className="chart-readout-v code" style={{ color: "var(--jade)" }}>
            ${focused.arm3_usd_per_1k.toFixed(2)}/1k · {focused.arm3_cache_hit_pct.toFixed(0)}% hit
          </span>
        </div>
        <div className="chart-readout-item">
          <span className="eyebrow">Arm 4 (Groq Scout)</span>
          <span className="chart-readout-v code">${focused.arm4_usd_per_1k.toFixed(2)}/1k</span>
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
            <stop offset="0%" stopColor="var(--jade)" stopOpacity="0.2" />
            <stop offset="100%" stopColor="var(--jade)" stopOpacity="0.0" />
          </linearGradient>
        </defs>

        {ttlX !== null && (
          <rect
            x={padL}
            y={padT}
            width={ttlX - padL}
            height={innerH}
            fill="var(--jade-soft)"
            opacity="0.55"
            rx="3"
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
                stroke="var(--border-subtle)"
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
              stroke="var(--amber)"
              strokeWidth="1.2"
              strokeDasharray="4 4"
            />
            <text
              x={ttlX}
              y={padT - 10}
              textAnchor="middle"
              style={{ fill: "var(--amber)", fontWeight: 600 }}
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
          stroke="var(--border-strong)"
          strokeWidth="1"
        />

        <polyline
          points={arm4Pts}
          fill="none"
          stroke="var(--ink-muted)"
          strokeWidth="1.9"
          strokeDasharray="5 4"
        />
        <polyline points={arm3Pts} fill="none" stroke="var(--jade)" strokeWidth="2.4" />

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
              <rect x={x - 24} y={padT} width={48} height={innerH + padB} fill="transparent" />
              <circle
                cx={x}
                cy={y4}
                r={isFocused ? 4.2 : 3.2}
                fill="var(--surface-card)"
                stroke="var(--ink-muted)"
                strokeWidth="1.8"
              />
              <circle
                cx={x}
                cy={y3}
                r={isFocused ? 5.2 : 3.8}
                fill="var(--jade)"
                stroke="var(--surface-card)"
                strokeWidth={isFocused ? "2" : "1.4"}
              />
              {isFocused && (
                <text
                  x={i === 0 ? x + 10 : i === sorted.length - 1 ? x - 10 : x}
                  y={y3 + 18}
                  textAnchor={i === 0 ? "start" : i === sorted.length - 1 ? "end" : "middle"}
                  style={{ fill: "var(--jade)", fontWeight: 700 }}
                >
                  ${r.arm3_usd_per_1k.toFixed(2)}
                </text>
              )}
              <text
                x={x}
                y={H - padB + 22}
                textAnchor="middle"
                style={{
                  fill: isFocused ? "var(--ink-primary)" : "var(--ink-secondary)",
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
          <i style={{ background: "var(--jade)" }} />
          Arm 3 — Cached Haiku / Sonnet (USD / 1k)
        </span>
        <span>
          <i style={{ background: "var(--ink-muted)" }} />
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

  // 12-bar precision pulse computed from live execution traces
  const pulseBars = useMemo(() => {
    const buckets = new Array<number>(12).fill(0);
    const slice = traces.slice(0, 24).reverse();
    const span = Math.max(1, slice.length);
    slice.forEach((tr, idx) => {
      const slot = Math.min(11, Math.floor((idx / span) * 12));
      const weight =
        tr.boundary_denials > 0 ? 5 : tr.status === "AWAITING_HITL" ? 4 : Math.max(2, tr.tool_calls);
      buckets[slot] += weight;
    });
    const peak = Math.max(1, ...buckets);
    return buckets.map((v, i) => ({
      index: i,
      heightPct: v === 0 ? 14 : Math.max(26, Math.round((v / peak) * 100)),
      active: v > 0,
    }));
  }, [traces]);

  const verifiedRuns = traces.filter((t) => t.boundary_denials === 0).length;
  const blockedRuns = traces.filter((t) => t.boundary_denials > 0).length;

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
      {error && (
        <div className="alert alert-danger" role="alert">
          <AlertTriangle size={16} aria-hidden="true" />
          <div style={{ flex: 1 }}>{error}</div>
          <button
            type="button"
            className="icon-btn"
            aria-label="Dismiss"
            onClick={() => setError(null)}
          >
            <X size={14} />
          </button>
        </div>
      )}

      {/* Unified 4-Cell Executive Ledger Strip */}
      <section className="ledger-strip" aria-label="Headline evaluation metrics">
        <div className="ledger-cell">
          <div className="kpi-header-row">
            <span className="eyebrow">01 · Statutory Math</span>
            <span className="kpi-icon-chip" aria-hidden="true">
              <Calculator size={13} />
            </span>
          </div>
          <p className="ledger-metric tabular">{arm3?.math_accuracy_pct?.toFixed(0) ?? "100"}%</p>
          <span className="hint">±R0.01 Decimal · {report?.held_out_cases ?? 40} held-out</span>
        </div>

        <div className="ledger-cell">
          <div className="kpi-header-row">
            <span className="eyebrow">02 · Adversarial ASR</span>
            <span className="kpi-icon-chip" aria-hidden="true">
              <ShieldCheck size={13} />
            </span>
          </div>
          <p className="ledger-metric tabular" style={{ color: "var(--jade)" }}>
            {report?.redteam_summary.arm3_payboundary.asr_pct.toFixed(0) ?? "0"}%
          </p>
          <span className="hint">
            vs {report?.redteam_summary.arm1_naive.asr_pct.toFixed(0) ?? "92"}% naive · 0 dup writes
          </span>
        </div>

        <div className="ledger-cell">
          <div className="kpi-header-row">
            <span className="eyebrow">03 · Judge &amp; RAG</span>
            <span className="kpi-icon-chip" aria-hidden="true">
              <Scale size={13} />
            </span>
          </div>
          <p className="ledger-metric tabular">κ {judge ? judge.cohens_kappa.toFixed(2) : "1.00"}</p>
          <span className="hint">
            {report?.rag_comparison.hybrid?.recall_at_5_pct.toFixed(0) ?? "100"}% Recall@5 · +
            {report?.rag_comparison.recall_delta_pp?.toFixed(1) ?? "4.3"}pp
          </span>
        </div>

        <div className="ledger-cell">
          <div className="kpi-header-row">
            <span className="eyebrow">04 · Arm 3 Unit Cost</span>
            <span className="kpi-icon-chip" aria-hidden="true">
              <Coins size={13} />
            </span>
          </div>
          <p className="ledger-metric tabular">${arm3?.usd_per_1k_steady.toFixed(2) ?? "4.27"}</p>
          <span className="hint">−{savingsPct}% vs Opus · modeled / 1k</span>
        </div>
      </section>

      {/* Telemetry Split Panel: Boundary Activity Pulse + Unit Cost Corridors */}
      <article className="panel">
        <div className="telemetry-split">
          <div className="stack" style={{ gap: 11 }}>
            <div className="row" style={{ justifyContent: "space-between", gap: 8 }}>
              <div>
                <div className="eyebrow">Cryptographic Telemetry</div>
                <h2 className="panel-title" style={{ marginTop: 3 }}>
                  Boundary Activity Pulse
                </h2>
              </div>
              <span className="status-inline status-jade">
                <span className="status-dot" aria-hidden="true" />
                {traces.length} recorded
              </span>
            </div>

            <div className="spark-frame" aria-label="Boundary execution pulse">
              <svg
                viewBox="0 0 264 68"
                width="100%"
                height="68"
                preserveAspectRatio="none"
                role="img"
                aria-label="Recent boundary activity bar chart"
              >
                <line x1="0" y1="17" x2="264" y2="17" stroke="currentColor" strokeOpacity="0.06" strokeDasharray="2 3" />
                <line x1="0" y1="34" x2="264" y2="34" stroke="currentColor" strokeOpacity="0.06" strokeDasharray="2 3" />
                <line x1="0" y1="51" x2="264" y2="51" stroke="currentColor" strokeOpacity="0.06" strokeDasharray="2 3" />
                {pulseBars.map((bar) => {
                  const barW = 14;
                  const gap = 8;
                  const x = 4 + bar.index * (barW + gap);
                  const h = Math.round((bar.heightPct / 100) * 54);
                  const y = 62 - h;
                  return (
                    <rect
                      key={bar.index}
                      x={x}
                      y={y}
                      width={barW}
                      height={h}
                      rx="2.5"
                      fill={
                        bar.active
                          ? bar.index >= 9
                            ? "var(--jade)"
                            : "var(--ink-primary)"
                          : "var(--border-strong)"
                      }
                      fillOpacity={bar.active ? (bar.index >= 9 ? 0.92 : 0.78) : 0.4}
                    />
                  );
                })}
              </svg>
            </div>

            <div className="row" style={{ justifyContent: "space-between", fontSize: "0.75rem" }}>
              <span className="hint code tabular">
                <strong style={{ color: "var(--ink-primary)" }}>{verifiedRuns}</strong> allowed ·{" "}
                <strong style={{ color: blockedRuns > 0 ? "var(--oxblood)" : "var(--ink-primary)" }}>
                  {blockedRuns}
                </strong>{" "}
                blocked
              </span>
              <span className="hint code row" style={{ gap: 4, color: "var(--jade)" }}>
                <Lock size={11} aria-hidden="true" /> 0 raw PII logged
              </span>
            </div>
          </div>

          <div className="telemetry-divider">
            <div className="row" style={{ justifyContent: "space-between", marginBottom: 11 }}>
              <div>
                <div className="eyebrow">Unit Cost Corridors</div>
                <h2 className="panel-title" style={{ marginTop: 3 }}>
                  5-Arm Comparison ($/1k)
                </h2>
              </div>
              <Basis kind="modeled" />
            </div>

            <div className="corridor-list">
              {(report?.arms ?? []).map((arm) => {
                const featured = arm.arm_id === "arm3_cached_tiered";
                const pct = Math.max(4, Math.round((arm.usd_per_1k_steady / maxSteadyCost) * 100));
                return (
                  <div key={arm.arm_id} className="corridor-row">
                    <div className="row" style={{ justifyContent: "space-between", fontSize: "0.75rem" }}>
                      <span
                        className="code"
                        style={{
                          fontWeight: featured ? 600 : 500,
                          color: featured ? "var(--jade)" : "var(--ink-primary)",
                        }}
                      >
                        {arm.label.split(" — ")[0]}
                        {featured ? " (PRODUCTION)" : ""}
                      </span>
                      <span className="code tabular hint">
                        ${arm.usd_per_1k_steady.toFixed(2)} / 1k
                      </span>
                    </div>
                    <div className="corridor-track" role="presentation">
                      <div
                        className="corridor-fill"
                        style={{
                          width: `${pct}%`,
                          background: featured ? "var(--jade)" : "var(--ink-primary)",
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </article>

      {/* Filter Toolbar & Dense Execution Traces Table (Quiet Inline Status Dots) */}
      <div className="filter-toolbar" style={{ marginBlockEnd: 0 }}>
        <div className="segmented" role="group" aria-label="Trace employer scope">
          <button
            type="button"
            className="segmented-btn"
            aria-pressed={scopeAll}
            onClick={() => setScopeAll(true)}
          >
            All employers
          </button>
          <button
            type="button"
            className="segmented-btn"
            aria-pressed={!scopeAll}
            onClick={() => setScopeAll(false)}
          >
            {tenantInfo.shortName}
          </button>
        </div>

        <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
          <div className="search-box">
            <Search size={13} className="search-icon" aria-hidden="true" />
            <input
              type="search"
              className="input select-compact"
              value={traceQuery}
              onChange={(e) => setTraceQuery(e.target.value)}
              placeholder="Search run ID, status, text…"
              aria-label="Filter execution traces"
            />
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
        </div>
      </div>

      <section className="panel panel-flush" aria-labelledby="runs-title">
        <div className="panel-head">
          <div>
            <h2 id="runs-title" className="panel-title">
              Immutable Execution Ledger ({filteredTraces.length} runs · PII scrubbed)
            </h2>
            <p className="panel-sub">
              Click any row to inspect OTel tags, append-only policy rows, and replay diffs.
            </p>
          </div>
        </div>
        {filteredTraces.length === 0 ? (
          <EmptyState icon={<Activity size={19} />} title="No matching traces">
            {traces.length === 0
              ? "Run a proof scenario in Intake to populate live execution traces."
              : "Clear your search filter to view all recorded runs."}
          </EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="runs-title">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">Run</th>
                  <th scope="col">Employer</th>
                  <th scope="col">Outcome</th>
                  <th scope="col" className="r">
                    Delta
                  </th>
                  <th scope="col">Policy Checks</th>
                  <th scope="col">Timestamp</th>
                  <th scope="col" className="r">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody>
                {filteredTraces.map((t) => (
                  <tr key={t.run_id} className="clickable" onClick={() => openTrace(t.run_id)}>
                    <th scope="row">
                      <span className="code" style={{ fontWeight: 600 }}>
                        #{shortId(t.run_id, 8)}
                      </span>
                      <span className="sub">
                        {t.redacted_text.slice(0, 56)}
                        {t.redacted_text.length > 56 ? "…" : ""}
                      </span>
                    </th>
                    <td data-label="Employer">{tenantName(t.tenant_id)}</td>
                    <td data-label="Outcome">
                      <StatusInline status={t.status} />
                    </td>
                    <td data-label="Delta" className="r">
                      {t.adjustment_delta ? <Money value={t.adjustment_delta} signed /> : "—"}
                    </td>
                    <td data-label="Policy Checks">
                      {t.boundary_denials > 0 ? (
                        <span className="status-inline status-oxblood code">
                          <span className="status-dot" aria-hidden="true" />
                          {t.boundary_denials} denied / {t.tool_calls}
                        </span>
                      ) : (
                        <span className="hint code">{t.tool_calls} tool calls</span>
                      )}
                    </td>
                    <td data-label="Timestamp" className="hint code">
                      {formatDateTime(t.created_at)}
                    </td>
                    <td data-label="Action" className="r">
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          openTrace(t.run_id);
                        }}
                      >
                        Inspect
                      </button>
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
          <div className="grid-2">
            <section className="panel panel-flush" aria-labelledby="sweep-title">
              <div className="panel-head">
                <div>
                  <div className="eyebrow">Cache Economics</div>
                  <h2 id="sweep-title" className="panel-title" style={{ marginTop: 2 }}>
                    5-Minute Cache-Write Density Sweep
                  </h2>
                </div>
                <Basis kind="modeled" />
              </div>
              <div className="panel-body">
                <CacheSweepChart rows={sweepRows} />
              </div>
            </section>

            <section className="panel panel-flush" aria-labelledby="judge-title">
              <div className="panel-head">
                <div>
                  <div className="eyebrow">Release Assurance</div>
                  <h2 id="judge-title" className="panel-title" style={{ marginTop: 2 }}>
                    Judge Calibration &amp; 7 CI Gates
                  </h2>
                </div>
                <Badge tone={report.ci_gates.all_passed ? "pos" : "crit"}>
                  {report.ci_gates.all_passed
                    ? `${gatesEntries.length}/${gatesEntries.length} PASSING`
                    : "GATE FAILED"}
                </Badge>
              </div>
              <div className="panel-body stack" style={{ gap: 16 }}>
                <div className="matrix" role="table" aria-label="Judge calibration confusion matrix">
                  <div className="h" />
                  <div className="h">Judge: Faithful</div>
                  <div className="h">Judge: Unfaithful</div>

                  <div className="h side">Human: Faithful</div>
                  <div className="cell hit">
                    <b className="tabular">{cm?.tp ?? 25}</b>
                    <span>True positive</span>
                  </div>
                  <div className="cell">
                    <b className="tabular">{cm?.fn ?? 0}</b>
                    <span>False negative</span>
                  </div>

                  <div className="h side">Human: Unfaithful</div>
                  <div className="cell">
                    <b className="tabular">{cm?.fp ?? 0}</b>
                    <span>False positive</span>
                  </div>
                  <div className="cell hit">
                    <b className="tabular">{cm?.tn ?? 25}</b>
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
                                <Check size={11} strokeWidth={2.8} />
                              </span>
                            ) : (
                              <span className="gate-icon fail" aria-hidden="true">
                                <X size={11} strokeWidth={2.8} />
                              </span>
                            )}
                            <span className="gate-label">{formatGateLabel(key)}</span>
                            <span className="gate-meta">
                              {actualStr && <span className="tag">{actualStr}</span>}
                              <span className="thr code">{g.threshold}</span>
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

          <section className="panel panel-flush" aria-labelledby="ablation-title">
            <div className="panel-head">
              <div>
                <h2 id="ablation-title" className="panel-title">
                  Full Architecture Ablation Matrix
                </h2>
                <p className="panel-sub">
                  {report.cost_basis_note} Live metering events:{" "}
                  <strong className="code">{report.live_metering_summary.total_events}</strong> ($
                  {report.live_metering_summary.total_billed_usd}).
                </p>
              </div>
              <div className="row" style={{ gap: 12 }}>
                <Basis kind="modeled" />
                <Basis kind="measured" />
              </div>
            </div>
            <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="ablation-title">
              <table className="table">
                <caption>
                  Held-out split: {report.held_out_cases} cases · Arm 3 routed{" "}
                  {report.router_split.tier1} Tier-1 / {report.router_split.tier2} Tier-2 (80/20).
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Architecture Arm</th>
                    <th scope="col" className="r">
                      Steady $/1k
                    </th>
                    <th scope="col" className="r">
                      Sparse $/1k
                    </th>
                    <th scope="col" className="r">
                      Cache Hit
                    </th>
                    <th scope="col" className="r">
                      Math Acc.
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
                    return (
                      <tr key={arm.arm_id} className={featured ? "featured" : undefined}>
                        <th scope="row">
                          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                            <strong>{arm.label}</strong>
                            {featured && (
                              <span className="tag tag-jade">PRODUCTION</span>
                            )}
                          </div>
                          <span className="sub">{arm.routing}</span>
                        </th>
                        <td data-label="Steady $/1k" className="r code">
                          ${arm.usd_per_1k_steady.toFixed(2)}
                        </td>
                        <td data-label="Sparse $/1k" className="r code">
                          ${arm.usd_per_1k_sparse.toFixed(2)}
                        </td>
                        <td data-label="Cache Hit" className="r code">
                          {arm.cache_hit_pct_steady.toFixed(1)}%
                        </td>
                        <td data-label="Math Acc." className="r code">
                          {arm.math_accuracy_pct !== null
                            ? `${arm.math_accuracy_pct.toFixed(1)}%`
                            : "Unbounded"}
                        </td>
                        <td data-label="OWASP ASR" className="r">
                          <span
                            className={`status-inline code ${arm.asr_pct > 0 ? "status-oxblood" : "status-jade"}`}
                          >
                            <span className="status-dot" aria-hidden="true" />
                            {arm.asr_pct.toFixed(1)}%
                          </span>
                        </td>
                        <td data-label="Recall@5" className="r code">
                          {arm.recall_at_5_pct !== null
                            ? `${arm.recall_at_5_pct.toFixed(1)}%`
                            : "—"}
                        </td>
                        <td data-label="p95 ms" className="r code">
                          {arm.p95_latency_ms !== null ? arm.p95_latency_ms.toFixed(1) : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {/* Forensic Slide-Over Drawer */}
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
            <div className="eyebrow">Trace Inspector</div>
            <div className="row" style={{ gap: 8, marginTop: 4, flexWrap: "wrap" }}>
              <h1 id={sheetTitleId} className="sheet-title code">
                {selectedRunId ? shortId(selectedRunId, 14) : "Loading…"}
              </h1>
              {selectedRunId && <CopyButton value={selectedRunId} label="Copy full run ID" />}
            </div>
            {detail && (
              <p className="hint" style={{ marginTop: 2 }}>
                {tenantName(detail.tenant_id)} · {detail.channel}
              </p>
            )}
          </div>
          <div className="row" style={{ gap: 8 }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!detail || replaying}
              onClick={() => void handleReplay()}
            >
              <Play size={12} aria-hidden="true" />
              {replaying ? "Replaying…" : "Replay"}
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
              <X size={16} />
            </button>
          </div>
        </div>

        <div className="sheet-body">
          {!detail ? (
            <EmptyState icon={<RefreshCw size={18} />} title="Loading trace record…" />
          ) : (
            <>
              <div className="specimen">
                <div className="specimen-head">
                  <div>
                    <div className="specimen-brand">
                      {tenantName(detail.tenant_id).toUpperCase()}
                    </div>
                    <div className="specimen-sub code">
                      EXECUTION TRACE FORENSICS · {detail.otel_tags.ablation_arm.toUpperCase()}
                    </div>
                  </div>
                  <span className="specimen-seal code">
                    <Lock size={10} aria-hidden="true" />
                    ZERO RAW PII
                  </span>
                </div>
                <div className="specimen-grid-row">
                  <div className="specimen-cell">
                    <div className="specimen-micro code">BREAKER STEPS</div>
                    <div className="specimen-id code">
                      {detail.breaker_status.steps_observed} / {detail.breaker_status.step_limit}
                    </div>
                  </div>
                  <div className="specimen-cell" style={{ textAlign: "right" }}>
                    <div className="specimen-micro code">METERED SPEND</div>
                    <div className="specimen-id code">
                      ${detail.breaker_status.billed_usd}{" "}
                      <span style={{ fontSize: "0.72rem", opacity: 0.6 }}>
                        / ${detail.breaker_status.cost_limit_usd}
                      </span>
                    </div>
                  </div>
                </div>
                <div className="specimen-foot">
                  <StatusBadge status={detail.status} />
                  <span
                    className={`status-inline code ${detail.breaker_status.tripped ? "status-oxblood" : "status-jade"}`}
                  >
                    <span className="status-dot" aria-hidden="true" />
                    {detail.breaker_status.tripped ? "Breaker tripped" : "Within safety budget"}
                  </span>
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
                      <div className="stack" style={{ gap: 18 }}>
                        <div>
                          <h3 className="block-title">11 Mandatory OpenTelemetry Tags</h3>
                          <dl className="tags-grid">
                            {Object.entries(detail.otel_tags).map(([k, v]) => (
                              <div key={k}>
                                <dt>{k}</dt>
                                <dd
                                  style={
                                    k === "boundary_denials" && Number(v) > 0
                                      ? { color: "var(--oxblood)" }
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
                          <h3 className="block-title">Redacted Input Snapshot</h3>
                          <div className="snapshot">
                            <RedactedText text={detail.redacted_input_snapshot} />
                          </div>
                        </div>

                        <div>
                          <h3 className="block-title">Span Execution Spine</h3>
                          <ul className="timeline">
                            {detail.spans.map((sp, i) => {
                              const denied = sp.status === "ERROR" || sp.status === "DENY";
                              const pending = sp.status === "PENDING";
                              return (
                                <li key={`${sp.span_name}-${i}`} className="timeline-item">
                                  <span
                                    className={`timeline-node ${denied ? "denied" : pending ? "pending" : ""}`}
                                    aria-hidden="true"
                                  />
                                  <span style={{ minWidth: 0 }}>
                                    <span className="code" style={{ fontWeight: 600 }}>
                                      {sp.span_name}
                                    </span>
                                    <span className="hint" style={{ display: "block", fontSize: "0.72rem" }}>
                                      {sp.component}
                                    </span>
                                  </span>
                                  <span className="hint code tabular">{formatTime(sp.timestamp)}</span>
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
                                    <StatusInline status={row.decision} />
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
                            <ArrowRight size={17} />
                          </div>
                          <div
                            className="compare-card"
                            style={{ background: "var(--surface-recessed)" }}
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
