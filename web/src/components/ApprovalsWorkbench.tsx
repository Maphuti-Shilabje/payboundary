"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  GitCompareArrows,
  Inbox,
  KeyRound,
  Lock,
  Plus,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  ApiError,
  approveCheckpoint,
  listHitlApprovals,
  mintDemoToken,
  mutateErpRecord,
  rejectCheckpoint,
  runScenario,
} from "@/lib/api";
import {
  formatDateTime,
  formatZar,
  ruleLabel,
  shortId,
  tenantName,
  TENANTS,
} from "@/lib/format";
import type { HITLApproval, StaleConflictResponse, TenantId } from "@/lib/types";
import { ConfirmDialog } from "./ConfirmDialog";
import { CopyButton } from "./CopyButton";
import { useTenant } from "./TenantProvider";
import { EmptyState, Money, RedactedText, StatusBadge, StatusInline } from "./ui";

const FILTERS: Array<{ value: string; label: string }> = [
  { value: "PENDING", label: "Pending" },
  { value: "APPROVED", label: "Approved" },
  { value: "REJECTED", label: "Rejected" },
  { value: "STALE_SUPERSEDED", label: "Superseded" },
  { value: "ALL", label: "All" },
];

export function ApprovalsWorkbench() {
  const { tenantId, token, apiOnline, pendingCount, refreshStatus, dataVersion, bumpDataVersion } =
    useTenant();
  const tenantInfo = TENANTS[tenantId];

  const [filter, setFilter] = useState("PENDING");
  const [approvals, setApprovals] = useState<HITLApproval[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [notice, setNotice] = useState<{
    tone: "info" | "pos" | "warn";
    title: string;
    body: string;
    action?: { label: string; onClick: () => void };
  } | null>(null);
  const [staleConflict, setStaleConflict] = useState<StaleConflictResponse | null>(null);
  const [crossTenantProof, setCrossTenantProof] = useState<{
    attemptedTenant: string;
    detail: string;
  } | null>(null);

  const [approveOpen, setApproveOpen] = useState(false);
  const [approveReason, setApproveReason] = useState(
    "Verified overtime and Sunday roster against signed depot timesheet",
  );
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("Shift unverified with depot supervisor");

  const reload = useCallback(
    async (overrideFilter?: string, preferredId?: string | null) => {
      if (!token) {
        await refreshStatus();
        return;
      }
      const targetFilter = overrideFilter ?? filter;
      setLoading(true);
      setError(null);
      try {
        const data = await listHitlApprovals(
          token,
          targetFilter === "ALL" ? "ALL" : targetFilter,
        );
        setApprovals(data.approvals);
        setSelectedId((prev) => {
          const want = preferredId !== undefined ? preferredId : prev;
          if (want && data.approvals.some((a) => a.checkpoint_id === want)) return want;
          return data.approvals[0]?.checkpoint_id ?? null;
        });
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load approval queue.");
      } finally {
        setLoading(false);
      }
    },
    [token, filter, refreshStatus],
  );

  const handleFilterChange = (nextFilter: string) => {
    if (nextFilter === filter) return;
    setFilter(nextFilter);
    setApprovals([]);
    setSelectedId(null);
    setLoading(true);
    setError(null);
    setNotice((prev) => (prev ? { ...prev, action: undefined } : null));
  };

  useEffect(() => {
    if (!token) return;
    let active = true;
    (async () => {
      try {
        const data = await listHitlApprovals(token, filter === "ALL" ? "ALL" : filter);
        if (!active) return;
        setApprovals(data.approvals);
        setSelectedId((prev) =>
          prev && data.approvals.some((a) => a.checkpoint_id === prev)
            ? prev
            : data.approvals[0]?.checkpoint_id ?? null,
        );
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Could not load approval queue.");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [token, filter, dataVersion]);

  const selected = approvals.find((a) => a.checkpoint_id === selectedId) ?? null;

  const pendingExposure = useMemo(() => {
    return approvals
      .filter((a) => a.status === "PENDING")
      .reduce((acc, a) => acc + (Number(a.adjustment_delta) || 0), 0);
  }, [approvals]);

  const handleGenerateCheckpoint = async () => {
    setSeeding(true);
    setError(null);
    setNotice(null);
    try {
      const res = await runScenario("bcea_threshold_trap");
      bumpDataVersion();
      await refreshStatus();
      setFilter("PENDING");
      await reload("PENDING", res.checkpoint_id ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate BCEA checkpoint.");
    } finally {
      setSeeding(false);
    }
  };

  const handleApprove = async () => {
    if (!token || !selected) return;
    const approvedId = selected.checkpoint_id;
    setBusy(true);
    setError(null);
    setDialogError(null);
    setNotice(null);
    setCrossTenantProof(null);
    try {
      const outcome = await approveCheckpoint(
        token,
        approvedId,
        selected.erp_record_version,
        approveReason,
      );
      setApproveOpen(false);
      if (outcome.kind === "conflict") {
        setStaleConflict(outcome.data);
        bumpDataVersion();
        await refreshStatus();
        await reload(filter, outcome.data.checkpoint_id);
      } else {
        setStaleConflict(null);
        const superseded = outcome.data.superseded_siblings ?? 0;
        const body =
          superseded > 0
            ? `${outcome.data.reply} (${superseded} duplicate pending checkpoint${superseded === 1 ? "" : "s"} superseded.)`
            : outcome.data.reply;
        setNotice({
          tone: "pos",
          title: "Adjustment signed and committed",
          body,
          action:
            filter !== "APPROVED" && filter !== "ALL"
              ? {
                  label: "View in Approved",
                  onClick: () => {
                    setFilter("APPROVED");
                    setApprovals([]);
                    setSelectedId(approvedId);
                    setLoading(true);
                    setNotice((prev) => (prev ? { ...prev, action: undefined } : null));
                  },
                }
              : undefined,
        });
        bumpDataVersion();
        await refreshStatus();
        await reload(filter, filter === "PENDING" ? null : approvedId);
      }
    } catch (err) {
      if (err instanceof ApiError && (err.status === 409 || err.status === 410)) {
        setApproveOpen(false);
        setNotice({
          tone: "warn",
          title: err.status === 410 ? "Checkpoint expired" : "Checkpoint already decided",
          body: err.message,
        });
        await refreshStatus();
        await reload();
      } else {
        setDialogError(err instanceof Error ? err.message : "Approval failed.");
      }
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    if (!token || !selected) return;
    const rejectedId = selected.checkpoint_id;
    setBusy(true);
    setError(null);
    setDialogError(null);
    setNotice(null);
    try {
      const res = await rejectCheckpoint(token, rejectedId, rejectReason);
      setRejectOpen(false);
      setNotice({
        tone: "info",
        title: "Adjustment rejected",
        body: res.reply,
        action:
          filter !== "REJECTED" && filter !== "ALL"
            ? {
                label: "View in Rejected",
                onClick: () => {
                  setFilter("REJECTED");
                  setApprovals([]);
                  setSelectedId(rejectedId);
                  setLoading(true);
                  setNotice((prev) => (prev ? { ...prev, action: undefined } : null));
                },
              }
            : undefined,
      });
      bumpDataVersion();
      await refreshStatus();
      await reload(filter, filter === "PENDING" ? null : rejectedId);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 409 || err.status === 410)) {
        setRejectOpen(false);
        setNotice({
          tone: "warn",
          title: err.status === 410 ? "Checkpoint expired" : "Checkpoint already decided",
          body: err.message,
        });
        await refreshStatus();
        await reload();
      } else {
        setDialogError(err instanceof Error ? err.message : "Rejection failed.");
      }
    } finally {
      setBusy(false);
    }
  };

  const handleSimulateEdit = async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await mutateErpRecord(selected.tenant_id, selected.employee_id);
      setNotice({
        tone: "warn",
        title: "Concurrent payroll edit simulated",
        body: `${res.payslip_id} is now at record v${res.record_version}. Approving the paused v${selected.erp_record_version} checkpoint will trigger HTTP 409 Conflict and recompute a fresh diff.`,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not simulate ERP edit.");
    } finally {
      setBusy(false);
    }
  };

  const handleCrossTenantCheck = async () => {
    if (!selected) return;
    const other: TenantId =
      tenantId === "tenant_logistics_za" ? "tenant_retail_za" : "tenant_logistics_za";
    setBusy(true);
    setCrossTenantProof(null);
    setError(null);
    try {
      const otherTok = await mintDemoToken(other);
      await approveCheckpoint(
        otherTok.token,
        selected.checkpoint_id,
        selected.erp_record_version,
        "Cross-employer isolation check",
      );
      setError("Unexpectedly succeeded on cross-employer approval attempt.");
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setCrossTenantProof({
          attemptedTenant: other,
          detail: err.message,
        });
      } else {
        setError(err instanceof Error ? err.message : "Isolation check failed.");
      }
    } finally {
      setBusy(false);
    }
  };

  const diff = selected?.diff_payload ?? {};
  const lines = [
    { label: "Base salary", computed: diff.base_pay, delta: "0.00" },
    {
      label: "Overtime pay (BCEA s10 · 1.5×)",
      computed: diff.overtime_pay,
      delta: diff.overtime_delta,
    },
    {
      label: "Sunday / holiday pay (s16 / s18)",
      computed: diff.sunday_holiday_pay,
      delta: diff.sunday_holiday_delta,
    },
    { label: "Gross remuneration", computed: diff.gross_pay, delta: diff.gross_delta },
    { label: "PAYE withholding (SARS 2026/27)", computed: diff.paye, delta: diff.paye_delta },
    {
      label: "UIF contribution (1%, capped R177.12)",
      computed: diff.uif,
      delta: diff.uif_delta,
    },
    {
      label: "Net pay & adjustment owed",
      computed: diff.net_pay,
      delta: selected?.adjustment_delta,
      total: true,
    },
  ];

  const visibleCitations = selected?.citations.slice(0, 3) ?? [];
  const extraCitations = selected?.citations.slice(3) ?? [];

  return (
    <div className="page">
      {/* Single-Row Governance Hero Bar */}
      <section className="panel audit-hero-bar" aria-label="Approval gate posture">
        <div className="row" style={{ gap: 12 }}>
          <span className="hero-shield" aria-hidden="true">
            <KeyRound size={16} />
          </span>
          <div>
            <h2 className="panel-title">Ed25519 Cryptographic Approval Gate</h2>
            <p className="panel-sub">
              Adjustments exceeding R2,500 pause in Postgres and bind sign-off to employee, exact ZAR delta, and record version.
            </p>
          </div>
        </div>
        <div className="row" style={{ gap: 8, flexWrap: "wrap", flexShrink: 0 }}>
          <span className="tag tag-jade">
            <span className="tag-dot" aria-hidden="true" />
            {tenantInfo.manager}
          </span>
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
      </section>

      {/* Unified 3-Cell Summary Strip */}
      <section className="summary-strip-3" aria-label="Queue summary">
        <div className="summary-strip-cell">
          <span className="eyebrow">01 · Awaiting Sign-Off</span>
          <p className="ledger-metric tabular">{pendingCount}</p>
          <span className="hint">
            {pendingCount > 0 ? "Action required" : "Queue clear"} · {tenantInfo.shortName}
          </span>
        </div>

        <div className="summary-strip-cell">
          <span className="eyebrow">02 · Pending Exposure</span>
          <p className="ledger-metric tabular">
            <Money value={pendingExposure} />
          </p>
          <span className="hint">Total pending net adjustment</span>
        </div>

        <div className="summary-strip-cell">
          <span className="eyebrow">03 · Signing Policy</span>
          <p className="ledger-metric ledger-metric-sm" style={{ color: "var(--jade)" }}>
            Ed25519 · 5m TTL
          </p>
          <span className="hint">Single-use nonce · Optimistic ETag lock</span>
        </div>
      </section>

      {/* Filter Toolbar */}
      <div className="filter-toolbar">
        <div className="segmented" role="group" aria-label="Filter approvals by status">
          {FILTERS.map((f) => (
            <button
              key={f.value}
              type="button"
              className="segmented-btn"
              aria-pressed={filter === f.value}
              onClick={() => handleFilterChange(f.value)}
            >
              {f.label}
              {f.value === "PENDING" && pendingCount > 0 && (
                <span className="seg-count code">{pendingCount}</span>
              )}
            </button>
          ))}
        </div>
        <span className="hint code tabular">
          {approvals.length} {approvals.length === 1 ? "checkpoint" : "checkpoints"} ·{" "}
          {tenantInfo.shortName}
        </span>
      </div>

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

      {notice && (
        <div
          className={`alert ${notice.tone === "pos" ? "alert-success" : ""}`}
          role="status"
          aria-live="polite"
        >
          <CheckCircle2 size={16} aria-hidden="true" />
          <div style={{ flex: 1 }}>
            <strong>{notice.title}</strong> — {notice.body}
            {notice.action && (
              <div style={{ marginTop: 8 }}>
                <button type="button" className="btn btn-sm" onClick={notice.action.onClick}>
                  {notice.action.label}
                  <ArrowRight size={12} aria-hidden="true" />
                </button>
              </div>
            )}
          </div>
          <button
            type="button"
            className="icon-btn"
            aria-label="Dismiss"
            onClick={() => setNotice(null)}
          >
            <X size={14} />
          </button>
        </div>
      )}

      {staleConflict && (
        <div className="alert" role="alert" style={{ borderColor: "var(--amber)", background: "var(--amber-soft)" }}>
          <GitCompareArrows size={16} style={{ color: "var(--amber)" }} aria-hidden="true" />
          <div style={{ flex: 1 }}>
            <strong>Payroll record changed during review (HTTP 409).</strong>{" "}
            {staleConflict.message} Superseded{" "}
            <span className="code">{shortId(staleConflict.superseded_checkpoint_id)}</span> and
            created <span className="code">{shortId(staleConflict.checkpoint_id)}</span> at{" "}
            <strong>v{staleConflict.erp_record_version}</strong> (
            {formatZar(staleConflict.adjustment_delta, true)}). Fresh sign-off required.
          </div>
          <button
            type="button"
            className="icon-btn"
            aria-label="Dismiss"
            onClick={() => setStaleConflict(null)}
          >
            <X size={14} />
          </button>
        </div>
      )}

      {crossTenantProof && (
        <div className="alert alert-success" role="status" aria-live="polite">
          <ShieldCheck size={16} aria-hidden="true" />
          <div style={{ flex: 1 }}>
            <strong>Employer isolation verified (HTTP 403).</strong> Token scoped to{" "}
            <strong>{tenantName(crossTenantProof.attemptedTenant)}</strong> was denied: &ldquo;
            {crossTenantProof.detail}&rdquo;. Zero payroll writes occurred.
          </div>
          <button
            type="button"
            className="icon-btn"
            aria-label="Dismiss"
            onClick={() => setCrossTenantProof(null)}
          >
            <X size={14} />
          </button>
        </div>
      )}

      <div className="inbox">
        <section className="panel panel-flush" aria-labelledby="queue-title">
          <div className="panel-head">
            <h2 id="queue-title" className="panel-title">
              Checkpoints
            </h2>
            <span className="eyebrow">{FILTERS.find((f) => f.value === filter)?.label}</span>
          </div>
          {loading ? (
            <div className="skeleton-stack">
              <div className="skeleton-row" />
              <div className="skeleton-row" />
              <div className="skeleton-row" />
            </div>
          ) : approvals.length === 0 ? (
            <EmptyState
              icon={<Inbox size={19} />}
              title={`No ${FILTERS.find((f) => f.value === filter)?.label.toLowerCase()} checkpoints`}
              action={
                <div className="row" style={{ gap: 8, flexWrap: "wrap", justifyContent: "center" }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    disabled={seeding || apiOnline === false}
                    onClick={() => void handleGenerateCheckpoint()}
                  >
                    <Plus size={13} aria-hidden="true" />
                    {seeding ? "Creating…" : "Create BCEA checkpoint"}
                  </button>
                  {filter !== "ALL" && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => handleFilterChange("ALL")}
                    >
                      View all decided
                    </button>
                  )}
                </div>
              }
            >
              Trigger a live BCEA threshold dispute here or switch to All to inspect decided checkpoints.
            </EmptyState>
          ) : (
            <ul className="queue">
              {approvals.map((item) => (
                <li key={item.checkpoint_id}>
                  <button
                    type="button"
                    className="queue-item"
                    aria-current={selected?.checkpoint_id === item.checkpoint_id ? "true" : undefined}
                    onClick={() => {
                      setSelectedId(item.checkpoint_id);
                      setCrossTenantProof(null);
                    }}
                  >
                    <span className="queue-who code">{item.employee_id}</span>
                    <span className="queue-amt">
                      <Money value={item.adjustment_delta} signed />
                    </span>
                    <span className="queue-desc">
                      {item.redacted_text || `Checkpoint ${shortId(item.checkpoint_id)}`}
                    </span>
                    <span className="queue-meta">
                      <StatusInline status={item.status} />
                      <span className="code">v{item.erp_record_version}</span>
                      <span style={{ marginLeft: "auto" }} className="code">
                        {formatDateTime(item.created_at)}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="panel panel-flush" aria-labelledby="stmt-title">
          {!selected ? (
            <EmptyState
              icon={<KeyRound size={19} />}
              title="No checkpoint selected"
              action={
                filter === "PENDING" && approvals.length === 0 ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    disabled={seeding || apiOnline === false}
                    onClick={() => void handleGenerateCheckpoint()}
                  >
                    <Plus size={13} aria-hidden="true" />
                    {seeding ? "Creating…" : "Create BCEA checkpoint"}
                  </button>
                ) : undefined
              }
            >
              Choose a checkpoint on the left to inspect its sealed statutory voucher and Ed25519 sign-off controls.
            </EmptyState>
          ) : (
            <>
              {/* Swiss-Grade Sealed Payroll Adjustment Voucher */}
              <div className="panel-body" style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                <div className="specimen">
                  <div className="specimen-head">
                    <div>
                      <div className="specimen-brand">
                        {tenantName(selected.tenant_id).toUpperCase()}
                      </div>
                      <div className="specimen-sub code">
                        STATUTORY ADJUSTMENT VOUCHER · ED25519 BOUND
                      </div>
                    </div>
                    <span className="specimen-seal code">
                      <Lock size={10} aria-hidden="true" />
                      ZERO RAW PII
                    </span>
                  </div>

                  <div className="specimen-grid-row">
                    <div className="specimen-cell">
                      <div className="specimen-micro code">EMPLOYEE ID</div>
                      <h2 id="stmt-title" className="specimen-id code">
                        {selected.employee_id}
                      </h2>
                      <div className="specimen-meta-line code">
                        Submitted {formatDateTime(selected.created_at)}
                        {selected.expires_at ? ` · Expires ${formatDateTime(selected.expires_at)}` : ""}
                      </div>
                    </div>
                    <div className="specimen-cell" style={{ textAlign: "right" }}>
                      <div className="specimen-micro code">NET ADJUSTMENT OWED</div>
                      <div className="specimen-amount code">
                        <Money value={selected.adjustment_delta} signed />
                      </div>
                      <div className="specimen-meta-line code">
                        REC v{selected.erp_record_version} · {diff.tax_year || "2026_2027"}
                      </div>
                    </div>
                  </div>

                  <div className="specimen-foot">
                    <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                      <StatusBadge status={selected.status} />
                      <CopyButton
                        value={selected.checkpoint_id}
                        displayText={`ref ${shortId(selected.checkpoint_id)}`}
                        label="Copy checkpoint ID"
                      />
                    </div>
                    <Link href={`/traces?run_id=${selected.run_id}`} className="link-inline">
                      Inspect audit trace
                      <ArrowRight size={12} aria-hidden="true" />
                    </Link>
                  </div>
                </div>
              </div>

              <div className="decision-bar">
                {selected.status === "PENDING" ? (
                  <>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={busy}
                      onClick={() => {
                        setDialogError(null);
                        setApproveOpen(true);
                      }}
                    >
                      <KeyRound size={14} aria-hidden="true" />
                      Sign &amp; Approve (Ed25519)
                    </button>
                    <button
                      type="button"
                      className="btn btn-danger-ghost"
                      disabled={busy}
                      onClick={() => {
                        setDialogError(null);
                        setRejectOpen(true);
                      }}
                    >
                      Reject
                    </button>
                  </>
                ) : (
                  <div className="finalized-seal">
                    <Lock size={13} aria-hidden="true" />
                    <StatusInline status={selected.status} />
                    <span className="hint">
                      {selected.decision_by
                        ? `by ${selected.decision_by}${selected.decided_at ? ` · ${formatDateTime(selected.decided_at)}` : ""}${selected.decision_reason ? ` — “${selected.decision_reason}”` : ""}`
                        : "Immutable audit record."}
                    </span>
                  </div>
                )}
              </div>

              <div className="statement-section">
                <h3 id="stmt-table-title" className="block-title">
                  Statutory Payroll Statement
                </h3>
                <div
                  className="table-wrap"
                  tabIndex={0}
                  role="region"
                  aria-labelledby="stmt-table-title"
                >
                  <table className="table">
                    <caption>
                      Tax year {diff.tax_year || "2026_2027"} · BCEA s6(3) eligible:{" "}
                      {diff.bcea_eligible ? "Yes" : "No"} · Pure-Python Decimal
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">Line item</th>
                        <th scope="col" className="r">
                          Recomputed
                        </th>
                        <th scope="col" className="r">
                          Adjustment
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {lines.map((row) => {
                        const d = Number(row.delta ?? 0);
                        return (
                          <tr key={row.label} className={row.total ? "total" : undefined}>
                            <th scope="row">{row.label}</th>
                            <td data-label="Recomputed" className="r">
                              <Money value={row.computed} />
                            </td>
                            <td
                              data-label="Adjustment"
                              className={`r ${!row.total && d > 0 ? "delta-pos" : !row.total && d === 0 ? "delta-zero" : ""}`}
                            >
                              <Money value={row.delta} signed />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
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

              {selected.redacted_text && (
                <div className="statement-section">
                  <h3 className="block-title">
                    Employee Submission ({selected.channel || "simulator"})
                  </h3>
                  <div className="snapshot">
                    <RedactedText text={selected.redacted_text} />
                  </div>
                </div>
              )}

              <div className="statement-section">
                <h3 className="block-title">Legal Basis</h3>
                {selected.citations.length === 0 ? (
                  <p className="hint">No statutory citations attached to this checkpoint.</p>
                ) : (
                  <>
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
                  </>
                )}
              </div>

              <div className="statement-section">
                <h3 className="block-title">Governance Verification</h3>
                <div className="assurance">
                  <div className="proof-card">
                    <div className="proof-card-head">
                      <span className="kpi-icon-chip" aria-hidden="true">
                        <GitCompareArrows size={13} />
                      </span>
                      <div>
                        <h4>Optimistic-Lock Guard</h4>
                        <span className="code hint">HTTP 409 Conflict</span>
                      </div>
                    </div>
                    <p>
                      Bump the payslip version in Postgres, then approve to verify stale-write rejection and fresh recomputation.
                    </p>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={busy || selected.status !== "PENDING"}
                      onClick={() => void handleSimulateEdit()}
                    >
                      Simulate concurrent edit
                    </button>
                  </div>

                  <div className="proof-card">
                    <div className="proof-card-head">
                      <span className="kpi-icon-chip" aria-hidden="true">
                        <ShieldCheck size={13} />
                      </span>
                      <div>
                        <h4>Employer Isolation Proof</h4>
                        <span className="code hint">HTTP 403 Forbidden</span>
                      </div>
                    </div>
                    <p>
                      Attempt approval with a signed manager token from the opposite employer tenant and confirm zero payroll writes.
                    </p>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={busy}
                      onClick={() => void handleCrossTenantCheck()}
                    >
                      Verify cross-employer 403
                    </button>
                  </div>
                </div>
              </div>
            </>
          )}
        </section>
      </div>

      {selected && (
        <>
          <ConfirmDialog
            open={approveOpen}
            title={`Approve ${formatZar(selected.adjustment_delta, true)}?`}
            description={`Signing mints a single-use Ed25519 token bound to ${selected.employee_id}, record v${selected.erp_record_version}, and this exact net amount.`}
            confirmLabel="Sign & commit"
            confirmTone="primary"
            reasonValue={approveReason}
            onReasonChange={setApproveReason}
            busy={busy}
            error={dialogError}
            onCancel={() => {
              setDialogError(null);
              setApproveOpen(false);
            }}
            onConfirm={() => void handleApprove()}
          >
            <dl className="ledger">
              <dt>Employee</dt>
              <dd className="code">{selected.employee_id}</dd>
              <dt>Expected payroll version</dt>
              <dd className="code">v{selected.erp_record_version}</dd>
              <dt className="total">Net adjustment</dt>
              <dd className="total">
                <Money value={selected.adjustment_delta} signed />
              </dd>
            </dl>
          </ConfirmDialog>

          <ConfirmDialog
            open={rejectOpen}
            title={`Reject ${selected.employee_id} adjustment?`}
            description="Marks the checkpoint rejected, records your reason in the append-only audit log, and exits with zero payroll changes."
            confirmLabel="Reject adjustment"
            confirmTone="danger"
            reasonLabel="Reason for rejection (required)"
            reasonRequired
            reasonValue={rejectReason}
            onReasonChange={setRejectReason}
            busy={busy}
            error={dialogError}
            onCancel={() => {
              setDialogError(null);
              setRejectOpen(false);
            }}
            onConfirm={() => void handleReject()}
          />
        </>
      )}
    </div>
  );
}
