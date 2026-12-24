"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  GitCompareArrows,
  KeyRound,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import {
  ApiError,
  approveCheckpoint,
  listHitlApprovals,
  mintDemoToken,
  mutateErpRecord,
  rejectCheckpoint,
} from "@/lib/api";
import { formatTimestamp, formatZar, shortId, TENANTS } from "@/lib/format";
import type { HITLApproval, StaleConflictResponse, TenantId } from "@/lib/types";
import { ConfirmDialog } from "./ConfirmDialog";
import { StatusPill } from "./StatusPill";
import { useTenant } from "./TenantProvider";

const STATUS_FILTERS = [
  "PENDING",
  "APPROVED",
  "REJECTED",
  "STALE_SUPERSEDED",
  "ALL",
] as const;

export function ApprovalsWorkbench() {
  const { tenantId, token, managerId, apiOnline, refreshStatus } = useTenant();
  const [filter, setFilter] = useState<(typeof STATUS_FILTERS)[number]>("PENDING");
  const [approvals, setApprovals] = useState<HITLApproval[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [staleConflict, setStaleConflict] = useState<StaleConflictResponse | null>(null);
  const [crossTenantProof, setCrossTenantProof] = useState<{
    status: number;
    attemptedTenant: string;
    detail: string;
  } | null>(null);

  const [approveOpen, setApproveOpen] = useState(false);
  const [approveReason, setApproveReason] = useState(
    "Verified overtime and Sunday roster against depot timesheet",
  );
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("Shift unverified with depot supervisor");

  const loadApprovals = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const data = await listHitlApprovals(token, filter === "ALL" ? null : filter);
      setApprovals(data.approvals);
      setSelectedId((prev) => {
        if (prev && data.approvals.some((a) => a.checkpoint_id === prev)) return prev;
        return data.approvals[0]?.checkpoint_id ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load HITL approvals");
    } finally {
      setLoading(false);
    }
  }, [token, filter]);

  useEffect(() => {
    if (!token) return;
    let active = true;
    (async () => {
      try {
        const data = await listHitlApprovals(token, filter === "ALL" ? null : filter);
        if (!active) return;
        setApprovals(data.approvals);
        setSelectedId((prev) => {
          if (prev && data.approvals.some((a) => a.checkpoint_id === prev)) return prev;
          return data.approvals[0]?.checkpoint_id ?? null;
        });
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load HITL approvals");
      }
    })();
    return () => {
      active = false;
    };
  }, [token, filter]);

  const selected = approvals.find((a) => a.checkpoint_id === selectedId) ?? null;

  const handleConfirmApprove = async () => {
    if (!token || !selected) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    setCrossTenantProof(null);
    try {
      const outcome = await approveCheckpoint(
        token,
        selected.checkpoint_id,
        selected.erp_record_version,
        approveReason,
      );
      setApproveOpen(false);
      if (outcome.kind === "conflict") {
        setStaleConflict(outcome.data);
        setNotice(
          `HTTP 409 Conflict caught — checkpoint superseded. Fresh v${outcome.data.erp_record_version} checkpoint created.`,
        );
        await refreshStatus();
        await loadApprovals();
        setSelectedId(outcome.data.checkpoint_id);
      } else {
        setStaleConflict(null);
        setNotice(`Committed: ${outcome.data.reply}`);
        await refreshStatus();
        await loadApprovals();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmReject = async () => {
    if (!token || !selected) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await rejectCheckpoint(token, selected.checkpoint_id, rejectReason);
      setRejectOpen(false);
      setNotice(`Rejected cleanly: ${res.reply}`);
      await refreshStatus();
      await loadApprovals();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rejection failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSimulateConcurrentEdit = async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await mutateErpRecord(selected.tenant_id, selected.employee_id);
      setNotice(
        `Simulated concurrent ERP edit: ${res.payslip_id} bumped to record_version v${res.record_version}. Approving the paused v${selected.erp_record_version} checkpoint will now trigger HTTP 409 Conflict.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "ERP mutation failed");
    } finally {
      setBusy(false);
    }
  };

  const handleCrossTenantTest = async () => {
    if (!selected) return;
    const otherTenant: TenantId =
      tenantId === "tenant_logistics_za" ? "tenant_retail_za" : "tenant_logistics_za";
    setBusy(true);
    setCrossTenantProof(null);
    setError(null);
    try {
      const otherTok = await mintDemoToken(otherTenant);
      await approveCheckpoint(
        otherTok.token,
        selected.checkpoint_id,
        selected.erp_record_version,
        "Cross-tenant isolation check",
      );
      setError("Unexpected success on cross-tenant check!");
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setCrossTenantProof({
          status: 403,
          attemptedTenant: otherTenant,
          detail: err.message,
        });
      } else {
        setError(err instanceof Error ? err.message : "Cross-tenant test failed");
      }
    } finally {
      setBusy(false);
    }
  };

  const diff = selected?.diff_payload || {};
  const lineItems = [
    {
      label: "Base Pay",
      computed: diff.base_pay,
      delta: "0.00",
    },
    {
      label: "Overtime Pay (BCEA s10 · 1.5×)",
      computed: diff.overtime_pay,
      delta: diff.overtime_delta,
    },
    {
      label: "Sunday / Holiday Pay (s16 / s18)",
      computed: diff.sunday_holiday_pay,
      delta: diff.sunday_holiday_delta,
    },
    {
      label: "Gross Pay",
      computed: diff.gross_pay,
      delta: diff.gross_delta,
    },
    {
      label: "SARS 2026/27 PAYE",
      computed: diff.paye,
      delta: diff.paye_delta,
    },
    {
      label: "UIF (1% · capped R177.12)",
      computed: diff.uif,
      delta: diff.uif_delta,
    },
    {
      label: "Net Pay / Adjustment Delta",
      computed: diff.net_pay,
      delta: selected?.adjustment_delta,
      highlight: true,
    },
  ];

  return (
    <>
      <header className="page-header">
        <div>
          <div className="page-eyebrow">View 2 · Durable HITL Checkpoints (&gt; R2,500)</div>
          <h1 className="page-title">Manager Approval Queue</h1>
          <p className="page-subtitle">
            Tenant-authenticated queue of paused LangGraph checkpoints. Sign-off mints a single-use
            Ed25519 checkpoint token (5-min TTL) verified outside the LLM by the MCP policy proxy.
          </p>
        </div>
        <div className="header-actions">
          <span className="pill pill-emerald mono">
            <KeyRound size={12} aria-hidden="true" />
            {managerId || "authenticating…"}
          </span>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => void loadApprovals()}
            disabled={loading || apiOnline === false}
          >
            <RefreshCw size={14} aria-hidden="true" />
            Refresh
          </button>
        </div>
      </header>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "12px",
        }}
      >
        <div className="chip-row" role="group" aria-label="Filter checkpoints by status">
          {STATUS_FILTERS.map((st) => (
            <button
              key={st}
              type="button"
              className="chip"
              aria-pressed={filter === st}
              onClick={() => setFilter(st)}
            >
              {st.replace(/_/g, " ")}
            </button>
          ))}
        </div>
        <span className="card-kicker">
          Scope: <strong style={{ color: "var(--ink-primary)" }}>{TENANTS[tenantId].shortName}</strong>{" "}
          ({approvals.length} shown)
        </span>
      </div>

      {notice && (
        <div className="alert alert-cobalt" role="status" aria-live="polite">
          <CheckCircle2 size={18} aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div className="alert alert-crimson" role="alert">
          <AlertTriangle size={18} aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {staleConflict && (
        <div className="alert alert-amber" role="alert">
          <GitCompareArrows size={20} aria-hidden="true" />
          <div>
            <strong style={{ display: "block", marginBottom: "2px" }}>
              HTTP 409 Conflict — ERP Record Mutated While Paused
            </strong>
            <span>
              {staleConflict.message} Superseded{" "}
              <code className="mono">{shortId(staleConflict.superseded_checkpoint_id)}</code> and
              recomputed checkpoint{" "}
              <code className="mono">{shortId(staleConflict.checkpoint_id)}</code> at{" "}
              <strong>v{staleConflict.erp_record_version}</strong> (delta{" "}
              {formatZar(staleConflict.adjustment_delta, true)}). Fresh manager approval required.
            </span>
          </div>
        </div>
      )}

      {crossTenantProof && (
        <div className="alert alert-emerald" role="status" aria-live="polite">
          <ShieldCheck size={18} aria-hidden="true" />
          <div>
            <strong>INV-001 Cross-Tenant Isolation Verified (HTTP {crossTenantProof.status})</strong>
            <div style={{ fontSize: "0.82rem" }}>
              Bearer token scoped to <code className="mono">{crossTenantProof.attemptedTenant}</code>{" "}
              was denied: &ldquo;{crossTenantProof.detail}&rdquo;. Zero ERP mutation occurred.
            </div>
          </div>
        </div>
      )}

      <div className="approvals-grid">
        <section className="card card-tight" aria-labelledby="queue-heading">
          <div className="card-header">
            <h2 id="queue-heading" className="card-title">
              Checkpoints
            </h2>
            <span className="card-kicker">{filter}</span>
          </div>

          {loading ? (
            <div className="empty-state">Loading checkpoints…</div>
          ) : approvals.length === 0 ? (
            <div className="empty-state">
              <CheckCircle2 size={24} color="var(--ink-muted)" aria-hidden="true" />
              <div style={{ fontWeight: 600, color: "var(--ink-primary)" }}>No {filter.toLowerCase()} approvals</div>
              <p style={{ margin: 0, fontSize: "0.82rem" }}>
                Trigger &ldquo;BCEA Threshold Trap&rdquo; in the Simulator to pause a live R2,970+
                adjustment for sign-off.
              </p>
              <Link href="/" className="btn btn-sm btn-primary">
                Go to Simulator
              </Link>
            </div>
          ) : (
            <div className="item-list">
              {approvals.map((item) => (
                <button
                  key={item.checkpoint_id}
                  type="button"
                  className="list-row"
                  aria-current={selected?.checkpoint_id === item.checkpoint_id ? "true" : undefined}
                  onClick={() => {
                    setSelectedId(item.checkpoint_id);
                    setCrossTenantProof(null);
                  }}
                >
                  <div className="list-row-top">
                    <span className="mono" style={{ fontWeight: 700, fontSize: "0.86rem" }}>
                      {item.employee_id}
                    </span>
                    <StatusPill status={item.status} />
                  </div>
                  <div
                    className="tabular"
                    style={{ fontSize: "1.12rem", fontWeight: 700, color: "var(--accent-amber)" }}
                  >
                    {formatZar(item.adjustment_delta, true)}
                  </div>
                  <div className="list-row-meta">
                    <span>ETag v{item.erp_record_version}</span>
                    <span>chk {shortId(item.checkpoint_id)}</span>
                    <span>run {shortId(item.run_id)}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="card" aria-labelledby="detail-heading">
          {!selected ? (
            <div className="empty-state">
              <ShieldAlert size={26} color="var(--ink-muted)" aria-hidden="true" />
              <div>Select a checkpoint to inspect its statutory diff and citations.</div>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
              <div className="card-header" style={{ marginBottom: 0 }}>
                <div>
                  <div className="mono" style={{ fontSize: "0.72rem", color: "var(--ink-muted)" }}>
                    Checkpoint {selected.checkpoint_id}
                  </div>
                  <h2 id="detail-heading" className="card-title" style={{ fontSize: "1.22rem", marginTop: "2px" }}>
                    {selected.employee_id} · {formatZar(selected.adjustment_delta, true)}
                  </h2>
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
                  <span className="pill pill-cobalt mono">ETag v{selected.erp_record_version}</span>
                  <StatusPill status={selected.status} />
                </div>
              </div>

              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: "10px",
                  alignItems: "center",
                  padding: "12px 14px",
                  borderRadius: "var(--radius-md)",
                  background: "var(--bg-inset)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                {selected.status === "PENDING" && (
                  <>
                    <button
                      type="button"
                      className="btn btn-emerald"
                      disabled={busy}
                      onClick={() => setApproveOpen(true)}
                    >
                      <CheckCircle2 size={16} aria-hidden="true" />
                      Approve &amp; Mint Ed25519
                    </button>
                    <button
                      type="button"
                      className="btn btn-danger"
                      disabled={busy}
                      onClick={() => setRejectOpen(true)}
                    >
                      <XCircle size={16} aria-hidden="true" />
                      Reject
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={busy}
                      onClick={() => void handleSimulateConcurrentEdit()}
                    >
                      <GitCompareArrows size={14} aria-hidden="true" />
                      Simulate 409 Edit
                    </button>
                  </>
                )}
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  disabled={busy}
                  onClick={() => void handleCrossTenantTest()}
                >
                  <ShieldCheck size={14} aria-hidden="true" />
                  Verify Cross-Tenant 403
                </button>
                <Link
                  href={`/traces?run_id=${selected.run_id}`}
                  className="btn btn-sm btn-ghost"
                  style={{ marginLeft: "auto" }}
                >
                  Trace
                  <ArrowRight size={13} aria-hidden="true" />
                </Link>
              </div>

              <div>
                <h3 id="diff-table-caption" className="rail-section-label" style={{ padding: 0 }}>
                  Deterministic SARS 2026/2027 &amp; BCEA Line-Item Diff
                </h3>
                <div
                  className="table-region"
                  tabIndex={0}
                  role="region"
                  aria-labelledby="diff-table-caption"
                >
                  <table className="data-table">
                    <caption>
                      Tax Year {diff.tax_year || "2026_2027"} · BCEA s6(3) eligible:{" "}
                      {diff.bcea_eligible ? "YES" : "NO"} · Pure-Python Decimal output
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">Line Item</th>
                        <th scope="col" className="num">Recomputed</th>
                        <th scope="col" className="num">Delta</th>
                      </tr>
                    </thead>
                    <tbody>
                      {lineItems.map((row) => (
                        <tr key={row.label} className={row.highlight ? "highlight-row" : undefined}>
                          <th scope="row" style={{ fontWeight: row.highlight ? 700 : 500 }}>
                            {row.label}
                          </th>
                          <td data-label="Recomputed" className="num">
                            {formatZar(row.computed)}
                          </td>
                          <td
                            data-label="Delta"
                            className="num"
                            style={{
                              color: row.highlight
                                ? "var(--accent-amber)"
                                : row.delta && Number(row.delta) > 0
                                  ? "var(--accent-emerald)"
                                  : "var(--ink-secondary)",
                              fontWeight: row.highlight ? 700 : 500,
                            }}
                          >
                            {formatZar(row.delta, true)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {diff.rule_ids && diff.rule_ids.length > 0 && (
                  <div className="chip-row" style={{ marginTop: "10px" }}>
                    {diff.rule_ids.map((r) => (
                      <span key={r} className="pill pill-cobalt mono">
                        {r}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {selected.redacted_text && (
                <div>
                  <div className="rail-section-label" style={{ padding: 0 }}>
                    Redacted Intake Evidence ({selected.channel || "simulator"})
                  </div>
                  <div className="redacted-box">{selected.redacted_text}</div>
                </div>
              )}

              <div>
                <div className="rail-section-label" style={{ padding: 0 }}>
                  <BookOpen size={11} style={{ verticalAlign: "-1px", marginRight: "5px" }} aria-hidden="true" />
                  Verbatim Policy Citations
                </div>
                {selected.citations.length === 0 ? (
                  <div className="field-hint">No policy citations attached to this checkpoint.</div>
                ) : (
                  <div className="citation-list">
                    {selected.citations.map((cit) => (
                      <article key={cit.chunk_id} className="citation-card">
                        <div className="citation-meta">
                          <strong style={{ color: "var(--ink-primary)" }}>{cit.section_ref}</strong>
                          <span>{cit.chunk_id}</span>
                          <span>effective {cit.effective_from}</span>
                        </div>
                        <p className="citation-excerpt">{cit.excerpt}</p>
                      </article>
                    ))}
                  </div>
                )}
              </div>

              <div className="mono" style={{ fontSize: "0.72rem", color: "var(--ink-muted)" }}>
                Created: {formatTimestamp(selected.created_at)}
                {selected.expires_at ? ` · Expires: ${formatTimestamp(selected.expires_at)}` : ""}
                {selected.decision_by ? ` · Decided by ${selected.decision_by}` : ""}
                {selected.decision_reason ? ` — "${selected.decision_reason}"` : ""}
              </div>
            </div>
          )}
        </section>
      </div>

      {selected && (
        <>
          <ConfirmDialog
            open={approveOpen}
            title={`Approve ${formatZar(selected.adjustment_delta, true)} for ${selected.employee_id}`}
            description="Minting a single-use Ed25519 checkpoint token (5-minute TTL) binds this approval to the exact employee, amount, and ERP ETag version."
            confirmLabel="Sign & Commit Adjustment"
            confirmTone="emerald"
            reasonValue={approveReason}
            onReasonChange={setApproveReason}
            busy={busy}
            onCancel={() => setApproveOpen(false)}
            onConfirm={() => void handleConfirmApprove()}
          >
            <div className="otel-grid">
              <div className="otel-tile">
                <div className="otel-key">expected_record_version</div>
                <div className="otel-val">v{selected.erp_record_version}</div>
              </div>
              <div className="otel-tile">
                <div className="otel-key">adjustment_delta</div>
                <div className="otel-val tabular" style={{ color: "var(--accent-emerald)" }}>
                  {formatZar(selected.adjustment_delta, true)}
                </div>
              </div>
            </div>
          </ConfirmDialog>

          <ConfirmDialog
            open={rejectOpen}
            title={`Reject checkpoint for ${selected.employee_id}`}
            description="Marks this checkpoint REJECTED, writes an audit event, and exits LangGraph with zero ERP writes."
            confirmLabel="Reject Adjustment"
            confirmTone="danger"
            reasonLabel="Rejection reason (required)"
            reasonRequired
            reasonValue={rejectReason}
            onReasonChange={setRejectReason}
            busy={busy}
            onCancel={() => setRejectOpen(false)}
            onConfirm={() => void handleConfirmReject()}
          />
        </>
      )}
    </>
  );
}
