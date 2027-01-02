"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import {
  Check,
  ChevronDown,
  ChevronRight,
  Cpu,
  Inbox,
  LineChart,
  Menu,
  MessagesSquare,
  RotateCcw,
  Search,
  Send,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { resetDemoPayslips } from "@/lib/api";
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
    <svg className="brand-mark" viewBox="0 0 30 30" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="pb-mark-bg" x1="0" y1="0" x2="30" y2="30" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#17614e" />
          <stop offset="100%" stopColor="#092921" />
        </linearGradient>
        <linearGradient id="pb-mark-gold" x1="16" y1="19" x2="23" y2="23" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#e4c37b" />
          <stop offset="100%" stopColor="#b88a3e" />
        </linearGradient>
      </defs>
      <rect x="0.5" y="0.5" width="29" height="29" rx="7.5" fill="url(#pb-mark-bg)" stroke="rgba(255,255,255,0.16)" />
      <path
        d="M9 8.5h7.4a4.2 4.2 0 0 1 0 8.4H11.6v4.6"
        stroke="#f3f6f4"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M17.5 21.5h3.8"
        stroke="url(#pb-mark-gold)"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

const ROUTE_META: Array<{ href: string; label: string; short: string; key: string; icon: typeof MessagesSquare }> = [
  { href: "/", label: "Payroll Exception Intake", short: "Intake", key: "1", icon: MessagesSquare },
  { href: "/approvals", label: "Manager Approval Queue", short: "Approvals", key: "2", icon: Inbox },
  { href: "/traces", label: "Assurance & Unit Economics", short: "Assurance", key: "3", icon: LineChart },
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
  const [resetBusy, setResetBusy] = useState(false);
  const [resetMsg, setResetMsg] = useState<string | null>(null);

  const envDialogRef = useRef<HTMLDialogElement | null>(null);
  const envTitleId = useId();

  const desktopCollapsed = useSyncExternalStore(
    subscribeSidebar,
    getSidebarSnapshot,
    getSidebarServerSnapshot,
  );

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
      if (e.key === "1") router.push("/");
      else if (e.key === "2") router.push("/approvals");
      else if (e.key === "3") router.push("/traces");
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [cmdOpen, envOpen, router]);

  const statusTone = apiOnline === true ? "pos" : apiOnline === false ? "crit" : "warn";
  const statusText =
    apiOnline === true
      ? "Operational"
      : apiOnline === false
        ? "Offline"
        : "Connecting";

  const llmLabel =
    health?.llm_provider === "groq" ? "Groq Live" : "Deterministic";
  const telegramOn = health?.telegram_channel === "configured";

  const handleReset = async () => {
    setResetBusy(true);
    setResetMsg(null);
    try {
      await resetDemoPayslips();
      await refreshStatus();
      bumpDataVersion();
      setResetMsg("Synthetic demo payslips restored. Audit history preserved.");
    } catch {
      setResetMsg("Reset unavailable while backend is unreachable.");
    } finally {
      setResetBusy(false);
    }
  };

  const cycleEmployer = () => {
    const ids = Object.keys(TENANTS) as TenantId[];
    const idx = ids.indexOf(tenantId);
    setTenantId(ids[(idx + 1) % ids.length]);
  };

  return (
    <div className={`shell ${desktopCollapsed ? "shell--collapsed" : ""}`}>
      <aside id="sidebar" className={`sidebar ${menuOpen ? "open" : ""}`}>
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
            <span className="brand-word">PayBoundary</span>
            <span className="brand-sub">Payroll Governance</span>
          </span>
        </button>

        <div className="side-group">
          <p className="side-label" id="ws-label">
            Employer
          </p>
          <div className="employer-switcher">
            <button
              type="button"
              className="employer-trigger"
              aria-expanded={switcherOpen}
              aria-labelledby="ws-label"
              title={`${activeTenant.shortName} — ${activeTenant.sector}`}
              onClick={() => {
                if (desktopCollapsed) {
                  cycleEmployer();
                } else {
                  setSwitcherOpen((o) => !o);
                }
              }}
            >
              <span
                className="avatar"
                style={{ background: activeTenant.color }}
                aria-hidden="true"
              >
                {activeTenant.initials}
              </span>
              <span className="workspace-text">
                <span className="workspace-name">{activeTenant.shortName}</span>
                <span className="workspace-sub">{activeTenant.sector}</span>
              </span>
              <ChevronDown
                size={14}
                className={`switcher-caret ${switcherOpen ? "open" : ""}`}
                aria-hidden="true"
              />
            </button>

            {switcherOpen && (
              <div className="employer-menu" role="group" aria-label="Select employer">
                {(Object.keys(TENANTS) as TenantId[]).map((id) => {
                  const t = TENANTS[id];
                  const active = tenantId === id;
                  return (
                    <button
                      key={id}
                      type="button"
                      className="employer-option"
                      aria-pressed={active}
                      onClick={() => {
                        setTenantId(id);
                        setSwitcherOpen(false);
                      }}
                    >
                      <span
                        className="avatar avatar-sm"
                        style={{ background: t.color }}
                        aria-hidden="true"
                      >
                        {t.initials}
                      </span>
                      <span className="workspace-text">
                        <span className="workspace-name">{t.shortName}</span>
                        <span className="workspace-sub">{t.sector}</span>
                      </span>
                      {active && (
                        <Check
                          size={14}
                          className="workspace-check"
                          aria-hidden="true"
                        />
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        <div className="side-group">
          <p className="side-label">Workbench</p>
          <nav className="nav" aria-label="Primary">
            {ROUTE_META.map((item) => {
              const active =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              const Icon = item.icon;
              const count = item.href === "/approvals" ? pendingCount : 0;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className="nav-link"
                  aria-current={active ? "page" : undefined}
                  title={`${item.short} (${item.key})`}
                  onClick={() => setMenuOpen(false)}
                >
                  <Icon size={16} strokeWidth={1.85} aria-hidden="true" />
                  <span className="nav-label">{item.short}</span>
                  {count > 0 ? (
                    <span className="nav-count" aria-label={`${count} awaiting approval`}>
                      {count}
                    </span>
                  ) : (
                    <kbd className="nav-kbd" aria-hidden="true">
                      {item.key}
                    </kbd>
                  )}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="side-foot">
          <button
            type="button"
            className="rail-status-btn"
            onClick={() => setEnvOpen(true)}
            title={`System ${statusText} — click for environment & demo controls`}
          >
            <span className={`dot ${statusTone}`} aria-hidden="true" />
            <span className="rail-status-copy">
              <span className="rail-status-title">{statusText}</span>
              <span className="rail-status-sub">
                {apiOnline === true ? llmLabel : "Check runtime"}
              </span>
            </span>
            <SlidersHorizontal size={13} className="rail-status-icon" aria-hidden="true" />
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

      <div className="workspace-frame">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="top-icon-btn mobile-menu-btn"
              aria-expanded={menuOpen}
              aria-controls="sidebar"
              aria-label={menuOpen ? "Close navigation" : "Open navigation"}
              onClick={() => setMenuOpen((o) => !o)}
            >
              {menuOpen ? <X size={16} aria-hidden="true" /> : <Menu size={16} aria-hidden="true" />}
            </button>

            <div className="top-crumb">
              <span
                className="top-tenant-dot"
                style={{ background: activeTenant.color }}
                aria-hidden="true"
              />
              <span className="top-crumb-tenant">{activeTenant.shortName}</span>
              <ChevronRight size={13} className="top-crumb-sep" aria-hidden="true" />
              <span className="top-crumb-view">{activeRoute.short}</span>
            </div>

            <span className="top-pill hide-sm">SARS 2026/27 · BCEA R269.6k</span>
          </div>

          <div className="topbar-right">
            <button
              type="button"
              className="cmd-trigger"
              onClick={() => setCmdOpen(true)}
              aria-label="Open command palette"
            >
              <Search size={13} aria-hidden="true" />
              <span className="cmd-trigger-text">Quick action or scenario…</span>
              <kbd className="kbd">⌘K</kbd>
            </button>

            <button
              type="button"
              className="runtime-chip hide-md"
              onClick={() => setEnvOpen(true)}
              title="Inspect runtime & environment controls"
            >
              <span className={`dot ${statusTone}`} aria-hidden="true" />
              <span>{apiOnline === true ? llmLabel : statusText}</span>
              {apiOnline === true && telegramOn && (
                <span className="runtime-tg" title="Telegram channel configured">
                  <Send size={10} aria-hidden="true" />
                  TG
                </span>
              )}
            </button>

            <ThemeToggle />
          </div>
        </header>

        <main className="main">{children}</main>
      </div>

      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} />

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
              <h1 id={envTitleId} className="modal-title">
                Runtime &amp; Environment
              </h1>
              <p className="modal-desc" style={{ marginTop: 4 }}>
                Live telemetry from the PayBoundary API and statutory tables.
              </p>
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
              <span className="row" style={{ justifyContent: "flex-end", gap: 7 }}>
                <span className={`dot ${statusTone}`} aria-hidden="true" />
                {statusText}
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
            <dd>SARS 2026/27 · BCEA R269,600.90 p.a.</dd>
            <dt className="total">Active employer</dt>
            <dd className="total">{activeTenant.name}</dd>
          </dl>

          {resetMsg && (
            <div className="notice info" role="status" aria-live="polite">
              <div>{resetMsg}</div>
            </div>
          )}
        </div>
        <div className="modal-actions">
          {apiOnline === false && (
            <button
              type="button"
              className="btn"
              onClick={() => void refreshStatus()}
            >
              <RotateCcw size={13} aria-hidden="true" />
              Reconnect API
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
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setEnvOpen(false)}
          >
            Done
          </button>
        </div>
      </dialog>
    </div>
  );
}
