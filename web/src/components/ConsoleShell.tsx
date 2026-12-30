"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, useSyncExternalStore } from "react";
import {
  Check,
  Inbox,
  LineChart,
  Menu,
  MessagesSquare,
  RotateCcw,
  X,
} from "lucide-react";
import { resetDemoPayslips } from "@/lib/api";
import { TENANTS } from "@/lib/format";
import type { TenantId } from "@/lib/types";
import { useTenant } from "./TenantProvider";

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
    <svg className="brand-mark" viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <rect width="28" height="28" rx="7" fill="#0F3D33" />
      <path d="M8 7.5h7.2a4.3 4.3 0 0 1 0 8.6H11v4.4" stroke="#F3EBDD" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M17.5 20.5h3" stroke="#C9A35B" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export function ConsoleShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { tenantId, setTenantId, apiOnline, health, pendingCount, refreshStatus, bumpDataVersion } =
    useTenant();
  const [menuOpen, setMenuOpen] = useState(false);
  const desktopCollapsed = useSyncExternalStore(
    subscribeSidebar,
    getSidebarSnapshot,
    getSidebarServerSnapshot,
  );
  const [resetBusy, setResetBusy] = useState(false);
  const [resetMsg, setResetMsg] = useState<string | null>(null);

  const toggleDesktopSidebar = () => {
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, desktopCollapsed ? "0" : "1");
    } catch {
      // Ignore storage quota or private-browsing errors.
    }
    window.dispatchEvent(new Event(SIDEBAR_EVENT));
  };

  const statusText =
    apiOnline === true
      ? "All systems operational"
      : apiOnline === false
        ? "Backend unreachable"
        : "Connecting…";

  const nav = [
    { href: "/", label: "Intake", icon: MessagesSquare },
    { href: "/approvals", label: "Approvals", icon: Inbox, count: pendingCount },
    { href: "/traces", label: "Assurance", icon: LineChart },
  ];

  const handleReset = async () => {
    setResetBusy(true);
    setResetMsg(null);
    try {
      await resetDemoPayslips();
      await refreshStatus();
      bumpDataVersion();
      setResetMsg("Demo payslips restored. Audit history kept.");
    } catch {
      setResetMsg("Reset is unavailable right now.");
    } finally {
      setResetBusy(false);
    }
  };

  return (
    <div className={`shell ${desktopCollapsed ? "shell--collapsed" : ""}`}>
      <header className="mobile-bar">
        <div className="row" style={{ gap: 10 }}>
          <BrandMark />
          <span className="brand-word">PayBoundary</span>
        </div>
        <button
          type="button"
          className="btn btn-sm btn-ghost"
          aria-expanded={menuOpen}
          aria-controls="sidebar"
          onClick={() => setMenuOpen((o) => !o)}
        >
          {menuOpen ? <X size={16} aria-hidden="true" /> : <Menu size={16} aria-hidden="true" />}
          Menu
        </button>
      </header>

      <aside id="sidebar" className={`sidebar ${menuOpen ? "" : "collapsed"}`}>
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
          <span className="brand-word">PayBoundary</span>
          <span className="brand-env">Demo</span>
        </button>

        <div className="side-group">
          <p className="side-label" id="ws-label">
            Employer
          </p>
          <div className="workspace" role="group" aria-labelledby="ws-label">
            {(Object.keys(TENANTS) as TenantId[]).map((id) => {
              const t = TENANTS[id];
              const active = tenantId === id;
              return (
                <button
                  key={id}
                  type="button"
                  className="workspace-opt"
                  aria-pressed={active}
                  title={`${t.shortName} — ${t.sector}`}
                  onClick={() => setTenantId(id)}
                >
                  <span className="avatar" style={{ background: t.color }} aria-hidden="true">
                    {t.initials}
                  </span>
                  <span className="workspace-text" style={{ minWidth: 0, flex: 1 }}>
                    <span className="workspace-name">{t.shortName}</span>
                    <span className="workspace-sub">{t.sector}</span>
                  </span>
                  {active && (
                    <Check
                      className="workspace-check"
                      size={15}
                      color="var(--brand)"
                      aria-hidden="true"
                    />
                  )}
                </button>
              );
            })}
          </div>
        </div>

        <div className="side-group">
          <p className="side-label">Workspace</p>
          <nav className="nav" aria-label="Primary">
            {nav.map((item) => {
              const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className="nav-link"
                  aria-current={active ? "page" : undefined}
                  title={item.label}
                  onClick={() => setMenuOpen(false)}
                >
                  <Icon size={16} strokeWidth={1.8} aria-hidden="true" />
                  <span className="nav-label">{item.label}</span>
                  {item.count ? (
                    <span className="nav-count" aria-label={`${item.count} awaiting approval`}>
                      {item.count}
                    </span>
                  ) : null}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="side-foot">
          <div className="sys-status" title={statusText}>
            <span
              className={`dot ${apiOnline === true ? "pos" : apiOnline === false ? "crit" : "warn"}`}
              aria-hidden="true"
            />
            <span className="sys-status-text">{statusText}</span>
          </div>
          {apiOnline === false && (
            <button
              type="button"
              className="link-btn"
              title="Reconnect to backend API"
              aria-label="Reconnect to backend API"
              onClick={() => void refreshStatus()}
            >
              <RotateCcw size={12} aria-hidden="true" />
              <span className="link-btn-text">Reconnect</span>
            </button>
          )}
          {apiOnline === true && health && (
            <p className="side-meta">
              Model: {health.llm_provider === "groq" ? "Groq live" : "Offline"}
              <br />
              Telegram: {health.telegram_channel === "configured" ? "Connected" : "Off"}
            </p>
          )}
          <p className="side-meta">
            SARS 2026/27 tax tables
            <br />
            BCEA threshold R269,600.90 p.a.
          </p>
          <button
            type="button"
            className="link-btn"
            title="Restore demo payslips"
            aria-label="Restore demo payslips"
            onClick={handleReset}
            disabled={resetBusy || apiOnline === false}
          >
            <RotateCcw size={12} aria-hidden="true" />
            <span className="link-btn-text">
              {resetBusy ? "Restoring…" : "Restore demo payslips"}
            </span>
          </button>
          <p role="status" aria-live="polite" className="side-meta" style={{ minHeight: 0 }}>
            {resetMsg}
          </p>
        </div>
      </aside>

      <main className="main">{children}</main>
    </div>
  );
}
