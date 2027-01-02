"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import {
  Check,
  ChevronDown,
  Cpu,
  FileCheck2,
  Inbox,
  Menu,
  MessagesSquare,
  Plus,
  RotateCcw,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { resetDemoPayslips, runScenario } from "@/lib/api";
import { TENANTS } from "@/lib/format";
import type { TenantId } from "@/lib/types";
import { CommandPalette } from "./CommandPalette";
import { useTenant } from "./TenantProvider";
import { ThemeToggle } from "./ThemeToggle";

const SIDEBAR_STORAGE_KEY = "payboundary.sidebarCollapsed";
const SIDEBAR_EVENT = "payboundary:sidebar-collapse";

function subscribeSidebar(onStoreChange: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const handler = () => onStoreChange();
  window.addEventListener("storage", handler);
  window.addEventListener(SIDEBAR_EVENT, handler);
  return () => {
    window.removeEventListener("storage", handler);
    window.removeEventListener(SIDEBAR_EVENT, handler);
  };
}

function getSidebarSnapshot(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function getSidebarServerSnapshot(): boolean {
  return false;
}

function BrandMark() {
  return (
    <svg className="brand-mark" viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <rect width="32" height="32" rx="7" fill="#141312" />
      <rect x="0.75" y="0.75" width="30.5" height="30.5" rx="6.25" stroke="#F4F3EF" strokeOpacity="0.16" strokeWidth="1.2" />
      <path
        d="M10 9h7.8a4.5 4.5 0 0 1 0 9H12.5v5"
        stroke="#F4F3EF"
        strokeWidth="2.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M18.2 22.8h4.3" stroke="#2EB685" strokeWidth="2.4" strokeLinecap="round" />
    </svg>
  );
}

const ROUTE_META: Array<{
  href: string;
  group: "OPERATIONS" | "GOVERNANCE & LEDGER";
  title: string;
  subtitle: string;
  short: string;
  icon: typeof MessagesSquare;
}> = [
  {
    href: "/",
    group: "OPERATIONS",
    title: "Payroll Exception Intake",
    subtitle: "POPIA-vaulted dispute adjudication, SARS 2026/27 math, and MCP write boundary.",
    short: "Intake",
    icon: MessagesSquare,
  },
  {
    href: "/approvals",
    group: "OPERATIONS",
    title: "Manager Approval Queue",
    subtitle: "Durable PostgreSQL checkpoints bound to single-use Ed25519 manager sign-off.",
    short: "Approvals",
    icon: Inbox,
  },
  {
    href: "/traces",
    group: "GOVERNANCE & LEDGER",
    title: "Assurance & Audit Ledger",
    subtitle: "Append-only policy audit log, OTel execution traces, and 5-arm unit economics.",
    short: "Assurance",
    icon: FileCheck2,
  },
];

export function ConsoleShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { tenantId, setTenantId, apiOnline, health, pendingCount, refreshStatus, bumpDataVersion } =
    useTenant();

  const [menuOpen, setMenuOpen] = useState(false);
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [envOpen, setEnvOpen] = useState(false);
  const [creatingCheckpoint, setCreatingCheckpoint] = useState(false);
  const [resetBusy, setResetBusy] = useState(false);
  const [toast, setToast] = useState<{ msg: string; tone: "success" | "danger" } | null>(null);

  const envDialogRef = useRef<HTMLDialogElement | null>(null);
  const toastTimerRef = useRef<number | null>(null);
  const envTitleId = useId();

  const desktopCollapsed = useSyncExternalStore(
    subscribeSidebar,
    getSidebarSnapshot,
    getSidebarServerSnapshot,
  );

  const showToast = useCallback((msg: string, tone: "success" | "danger" = "success") => {
    setToast({ msg, tone });
    if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => setToast(null), 4200);
  }, []);

  useEffect(() => {
    return () => {
      if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current);
    };
  }, []);

  const activeTenant = TENANTS[tenantId];
  const activeRoute =
    ROUTE_META.find((r) => (r.href === "/" ? pathname === "/" : pathname.startsWith(r.href))) ??
    ROUTE_META[0];

  const toggleDesktopSidebar = () => {
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, desktopCollapsed ? "0" : "1");
    } catch {
      // Ignore storage quota or private-browsing errors.
    }
    window.dispatchEvent(new Event(SIDEBAR_EVENT));
  };

  useEffect(() => {
    const dlg = envDialogRef.current;
    if (!dlg) return;
    if (envOpen && !dlg.open) dlg.showModal();
    else if (!envOpen && dlg.open) dlg.close();
  }, [envOpen]);

  useEffect(() => {
    let chordG = false;
    let chordTimer: number | null = null;
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((o) => !o);
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (cmdOpen || envOpen) return;
      const k = e.key.toLowerCase();
      if (chordG) {
        chordG = false;
        if (chordTimer !== null) window.clearTimeout(chordTimer);
        if (k === "i") router.push("/");
        else if (k === "a") router.push("/approvals");
        else if (k === "t") router.push("/traces");
        return;
      }
      if (k === "g") {
        chordG = true;
        chordTimer = window.setTimeout(() => {
          chordG = false;
        }, 700);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      if (chordTimer !== null) window.clearTimeout(chordTimer);
    };
  }, [cmdOpen, envOpen, router]);

  const handleQuickCheckpoint = async () => {
    setCreatingCheckpoint(true);
    try {
      await runScenario("bcea_threshold_trap");
      bumpDataVersion();
      await refreshStatus();
      router.push("/approvals");
      showToast("BCEA threshold checkpoint paused for Ed25519 sign-off.", "success");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Could not create checkpoint.", "danger");
    } finally {
      setCreatingCheckpoint(false);
    }
  };

  const handleReset = async () => {
    setResetBusy(true);
    try {
      await resetDemoPayslips();
      await refreshStatus();
      bumpDataVersion();
      setEnvOpen(false);
      showToast("Synthetic demo payslips restored (audit history intact).", "success");
    } catch {
      showToast("Reset unavailable while backend is unreachable.", "danger");
    } finally {
      setResetBusy(false);
    }
  };

  const cycleEmployer = () => {
    const ids = Object.keys(TENANTS) as TenantId[];
    const idx = ids.indexOf(tenantId);
    const next = ids[(idx + 1) % ids.length];
    setTenantId(next);
    showToast(`Switched active employer to ${TENANTS[next].shortName}.`, "success");
  };

  const llmLabel = health?.llm_provider === "groq" ? "Groq Live" : "Deterministic";
  const telegramOn = health?.telegram_channel === "configured";
  const managerEmail =
    tenantId === "tenant_logistics_za" ? "ops.highveld@payboundary.za" : "ops.capemetro@payboundary.za";

  const opsNav = ROUTE_META.filter((r) => r.group === "OPERATIONS");
  const govNav = ROUTE_META.filter((r) => r.group === "GOVERNANCE & LEDGER");

  return (
    <div className={`workspace-shell ${desktopCollapsed ? "shell--collapsed" : ""}`}>
      <aside id="sidebar" className={`sidebar ${menuOpen ? "open" : ""}`}>
        <div>
          <button
            type="button"
            className="brand brand-toggle"
            aria-expanded={!desktopCollapsed}
            aria-controls="sidebar"
            aria-label={desktopCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={desktopCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={toggleDesktopSidebar}
          >
            <BrandMark />
            <span className="brand-copy">
              <span className="brand-word">PAYBOUNDARY</span>
              <span className="brand-sub code">PAYROLL INFRASTRUCTURE</span>
            </span>
          </button>

          <div className="org-rail-header">
            <button
              type="button"
              className="org-switch-btn"
              aria-expanded={switcherOpen}
              title={`${activeTenant.shortName} — click to switch employer`}
              onClick={() => {
                if (desktopCollapsed) cycleEmployer();
                else setSwitcherOpen((o) => !o);
              }}
            >
              <span className="org-switch-copy">
                <span className="org-name">{activeTenant.shortName}</span>
                <span className="org-meta">
                  <span className="tag">EMPLOYER</span>
                  <span className="code hint">{tenantId === "tenant_logistics_za" ? "za-logistics" : "za-retail"}</span>
                </span>
              </span>
              <span className="org-initials-mini code" aria-hidden="true">
                {activeTenant.initials}
              </span>
              <ChevronDown
                size={13}
                className={`switcher-caret ${switcherOpen ? "open" : ""}`}
                aria-hidden="true"
              />
            </button>

            {switcherOpen && (
              <div className="org-menu" role="group" aria-label="Select employer">
                {(Object.keys(TENANTS) as TenantId[]).map((id) => {
                  const t = TENANTS[id];
                  const active = tenantId === id;
                  return (
                    <button
                      key={id}
                      type="button"
                      className="org-option"
                      aria-pressed={active}
                      onClick={() => {
                        setTenantId(id);
                        setSwitcherOpen(false);
                      }}
                    >
                      <span className="avatar-chip">{t.initials}</span>
                      <span className="org-option-copy">
                        <span className="org-option-name">{t.shortName}</span>
                        <span className="hint">{t.sector}</span>
                      </span>
                      {active && <Check size={13} aria-hidden="true" />}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div className="sidebar-group-label">Operations</div>
          <nav aria-label="Operations">
            <ul className="sidebar-nav">
              {opsNav.map((item) => {
                const active =
                  item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                const Icon = item.icon;
                const count = item.href === "/approvals" ? pendingCount : null;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      className="sidebar-nav-btn"
                      aria-current={active ? "page" : undefined}
                      title={item.short}
                      onClick={() => setMenuOpen(false)}
                    >
                      <span className="nav-item-lead">
                        <Icon size={15} strokeWidth={1.85} aria-hidden="true" />
                        <span className="nav-label">{item.short}</span>
                      </span>
                      {count !== null && (
                        <span className="nav-count code tabular" aria-label={`${count} pending`}>
                          {count}
                        </span>
                      )}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>

          <div className="sidebar-group-label">Governance &amp; Ledger</div>
          <nav aria-label="Governance and ledger">
            <ul className="sidebar-nav">
              {govNav.map((item) => {
                const active = pathname.startsWith(item.href);
                const Icon = item.icon;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      className="sidebar-nav-btn"
                      aria-current={active ? "page" : undefined}
                      title={item.short}
                      onClick={() => setMenuOpen(false)}
                    >
                      <span className="nav-item-lead">
                        <Icon size={15} strokeWidth={1.85} aria-hidden="true" />
                        <span className="nav-label">{item.short}</span>
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        </div>

        <div className="sidebar-footer">
          <div className="ledger-seal-box">
            <div className="row" style={{ justifyContent: "space-between", gap: 6 }}>
              <span className={`tag ${apiOnline === false ? "tag-oxblood" : "tag-jade"}`}>
                <span className="tag-dot" aria-hidden="true" />
                {apiOnline === false ? "API OFFLINE" : "BOUNDARY VERIFIED"}
              </span>
              <span className="code hint" style={{ fontSize: "0.68rem" }}>
                7/7
              </span>
            </div>
            <span className="code hint" style={{ fontSize: "0.68rem", marginTop: 2 }}>
              SARS 2026/27 · {llmLabel}
            </span>
          </div>

          <div className="rail-signatory">
            <div className="rail-signatory-name">{activeTenant.manager}</div>
            <div className="rail-signatory-sub">{managerEmail}</div>
          </div>

          <button
            type="button"
            className="btn btn-sm rail-runtime-btn"
            onClick={() => setEnvOpen(true)}
            title="Runtime & demo controls"
          >
            <SlidersHorizontal size={13} aria-hidden="true" />
            <span className="nav-label">Runtime &amp; Reset</span>
          </button>
        </div>
      </aside>

      {menuOpen && (
        <button
          type="button"
          className="mobile-scrim"
          aria-label="Close navigation menu"
          onClick={() => setMenuOpen(false)}
        />
      )}

      <div className="workspace-content">
        <header className="workspace-topbar">
          <div className="topbar-heading">
            <button
              type="button"
              className="top-icon-btn mobile-menu-btn"
              aria-expanded={menuOpen}
              aria-controls="sidebar"
              aria-label={menuOpen ? "Close navigation" : "Open navigation"}
              onClick={() => setMenuOpen((o) => !o)}
            >
              {menuOpen ? <X size={15} aria-hidden="true" /> : <Menu size={15} aria-hidden="true" />}
            </button>
            <div className="topbar-title-block">
              <h1 className="topbar-title">{activeRoute.title}</h1>
              <p className="topbar-sub">{activeRoute.subtitle}</p>
            </div>
          </div>

          <div className="topbar-controls">
            <button
              type="button"
              className={`tag tag-live ${apiOnline === false ? "tag-oxblood" : "tag-jade"}`}
              onClick={() => setEnvOpen(true)}
              title="Inspect runtime health and statutory tables"
              style={{ cursor: "pointer" }}
            >
              <span className="tag-dot" aria-hidden="true" />
              {apiOnline === true ? "LIVE" : apiOnline === false ? "OFFLINE" : "SYNC"}
            </button>

            <button
              type="button"
              className="cmd-trigger"
              onClick={() => setCmdOpen(true)}
              aria-label="Open command palette"
            >
              <Search size={13} aria-hidden="true" />
              <span className="cmd-trigger-text">Command…</span>
              <span className="kbd">⌘K</span>
            </button>

            <ThemeToggle />

            <button
              type="button"
              className="btn btn-primary hide-sm"
              disabled={creatingCheckpoint || apiOnline === false}
              onClick={() => void handleQuickCheckpoint()}
            >
              <Plus size={14} aria-hidden="true" />
              {creatingCheckpoint ? "Creating…" : "New Checkpoint"}
            </button>
          </div>
        </header>

        <main className="workspace-main">{children}</main>
      </div>

      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} onNotify={showToast} />

      <dialog
        ref={envDialogRef}
        className="modal"
        aria-labelledby={envTitleId}
        onCancel={(e) => {
          e.preventDefault();
          setEnvOpen(false);
        }}
        onClick={(e) => {
          if (e.target === envDialogRef.current) setEnvOpen(false);
        }}
      >
        <div className="modal-body">
          <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <div className="eyebrow">System Telemetry</div>
              <h1 id={envTitleId} className="modal-title" style={{ marginTop: 4 }}>
                Runtime &amp; Statutory Tables
              </h1>
            </div>
            <button
              type="button"
              className="icon-btn"
              aria-label="Close environment dialog"
              onClick={() => setEnvOpen(false)}
            >
              <X size={16} aria-hidden="true" />
            </button>
          </div>

          <dl className="ledger">
            <dt>API status</dt>
            <dd>
              <span
                className={`status-inline ${apiOnline === true ? "status-jade" : apiOnline === false ? "status-oxblood" : "status-amber"}`}
              >
                <span className="status-dot" aria-hidden="true" />
                {apiOnline === true ? "Operational" : apiOnline === false ? "Unreachable" : "Connecting"}
              </span>
            </dd>
            <dt>Extraction engine</dt>
            <dd className="code">
              <span className="row" style={{ justifyContent: "flex-end", gap: 6 }}>
                <Cpu size={13} aria-hidden="true" />
                {health?.llm_provider === "groq"
                  ? health.llm_model || "groq"
                  : "offline_deterministic"}
              </span>
            </dd>
            <dt>Telegram webhook</dt>
            <dd>{telegramOn ? "Configured" : "Standby"}</dd>
            <dt>Statutory tables</dt>
            <dd className="code">SARS 2026/27 · BCEA R269,600.90 p.a.</dd>
            <dt className="total">Active employer</dt>
            <dd className="total">{activeTenant.name}</dd>
          </dl>
        </div>
        <div className="modal-actions">
          {apiOnline === false && (
            <button type="button" className="btn" onClick={() => void refreshStatus()}>
              <RotateCcw size={13} aria-hidden="true" />
              Reconnect
            </button>
          )}
          <button
            type="button"
            className="btn"
            disabled={resetBusy || apiOnline === false}
            onClick={() => void handleReset()}
          >
            <RotateCcw size={13} aria-hidden="true" />
            {resetBusy ? "Restoring…" : "Restore demo payslips"}
          </button>
          <button type="button" className="btn btn-primary" onClick={() => setEnvOpen(false)}>
            Done
          </button>
        </div>
      </dialog>

      {toast && (
        <div className="toast-region" role="status" aria-live="polite">
          <div className={`toast toast-${toast.tone}`}>
            <span>{toast.msg}</span>
            <button
              type="button"
              className="btn-ghost"
              aria-label="Dismiss notification"
              onClick={() => setToast(null)}
            >
              <X size={13} aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
