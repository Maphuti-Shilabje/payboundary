"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import {
  Activity,
  CheckCircle2,
  ClipboardCheck,
  Menu,
  MessageSquareCode,
  RotateCcw,
  X,
} from "lucide-react";
import { API_BASE_URL, resetDemoPayslips } from "@/lib/api";
import { TENANTS } from "@/lib/format";
import type { TenantId } from "@/lib/types";
import { useTenant } from "./TenantProvider";

function BrandEmblem() {
  return (
    <svg
      className="brand-mark"
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
    >
      <rect width="36" height="36" rx="9" fill="#141C26" stroke="#2D3C4E" />
      <path
        d="M18 6.5L27 10.6V18.1C27 23.8 23.2 28.4 18 29.8C12.8 28.4 9 23.8 9 18.1V10.6L18 6.5Z"
        fill="#1B2635"
        stroke="#E5A93B"
        strokeWidth="1.6"
      />
      <path
        d="M13 18.2L16.3 21.5L23.2 14.5"
        stroke="#2EC27E"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function ConsoleShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { tenantId, setTenantId, apiOnline, managerId, pendingCount, refreshStatus } = useTenant();
  const [menuOpen, setMenuOpen] = useState(false);
  const [resetBusy, setResetBusy] = useState(false);
  const [resetMsg, setResetMsg] = useState<string | null>(null);

  const navItems = [
    { href: "/", label: "Dispute Simulator", icon: MessageSquareCode },
    {
      href: "/approvals",
      label: "HITL Approvals",
      icon: ClipboardCheck,
      badge: pendingCount > 0 ? pendingCount : undefined,
    },
    { href: "/traces", label: "Traces & Ablations", icon: Activity },
  ];

  const handleReset = async () => {
    setResetBusy(true);
    setResetMsg(null);
    try {
      await resetDemoPayslips();
      await refreshStatus();
      setResetMsg("Payslips reset (audit log kept)");
      setTimeout(() => setResetMsg(null), 4000);
    } catch {
      setResetMsg("Reset unavailable");
    } finally {
      setResetBusy(false);
    }
  };

  return (
    <div className="console-shell">
      <header className="mobile-header">
        <div className="brand-lockup" style={{ padding: 0 }}>
          <BrandEmblem />
          <div>
            <div className="brand-name">PayBoundary</div>
            <div className="brand-sub">SARS 2026/27 · BCEA</div>
          </div>
        </div>
        <button
          type="button"
          className="btn btn-sm btn-ghost"
          aria-expanded={menuOpen}
          aria-controls="console-sidebar"
          onClick={() => setMenuOpen((o) => !o)}
        >
          {menuOpen ? <X size={16} aria-hidden="true" /> : <Menu size={16} aria-hidden="true" />}
          {menuOpen ? "Close" : "Menu"}
        </button>
      </header>

      <aside
        id="console-sidebar"
        className={`console-rail ${menuOpen ? "" : "mobile-collapsed"}`}
      >
        <div className="brand-lockup">
          <BrandEmblem />
          <div>
            <div className="brand-name">PayBoundary</div>
            <div className="brand-sub">SARS 2026/27 · BCEA</div>
          </div>
        </div>

        <div>
          <div className="rail-section-label">Operations Console</div>
          <nav className="primary-nav" aria-label="Primary">
            {navItems.map((item) => {
              const active =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className="nav-link"
                  aria-current={active ? "page" : undefined}
                  onClick={() => setMenuOpen(false)}
                >
                  <span className="nav-link-inner">
                    <Icon size={17} aria-hidden="true" />
                    <span>{item.label}</span>
                  </span>
                  {item.badge !== undefined && (
                    <span className="nav-badge" aria-label={`${item.badge} pending approvals`}>
                      {item.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>
        </div>

        <div>
          <div className="rail-section-label">Active Tenant Scope</div>
          <div className="tenant-switcher" role="group" aria-label="Select active employer tenant">
            {(Object.keys(TENANTS) as TenantId[]).map((id) => {
              const t = TENANTS[id];
              const active = tenantId === id;
              return (
                <button
                  key={id}
                  type="button"
                  className="tenant-option"
                  aria-pressed={active}
                  onClick={() => setTenantId(id)}
                >
                  <span className="tenant-option-title">
                    <span>{t.shortName}</span>
                    {active && <CheckCircle2 size={14} color="var(--accent-cobalt)" aria-hidden="true" />}
                  </span>
                  <span className="tenant-option-id">{t.id}</span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="rail-footer">
          <div className="rail-status-card">
            <div className="status-dot-row">
              <span
                className={`status-dot ${
                  apiOnline === true ? "ok" : apiOnline === false ? "down" : "loading"
                }`}
                aria-hidden="true"
              />
              <span>
                {apiOnline === true
                  ? "API & Postgres Online"
                  : apiOnline === false
                    ? "API Offline"
                    : "Connecting…"}
              </span>
            </div>
            <div className="mono" style={{ fontSize: "0.68rem", color: "var(--ink-muted)" }}>
              {API_BASE_URL}
            </div>
            {managerId && (
              <div className="mono" style={{ fontSize: "0.68rem", color: "var(--accent-emerald)" }}>
                Auth: {managerId}
              </div>
            )}
          </div>

          <button
            type="button"
            className="btn btn-sm btn-ghost"
            onClick={handleReset}
            disabled={resetBusy || apiOnline === false}
          >
            <RotateCcw size={14} aria-hidden="true" />
            {resetBusy ? "Resetting…" : "Reset Synthetic ERP"}
          </button>
          {resetMsg && (
            <div role="status" aria-live="polite" style={{ fontSize: "0.72rem", color: "var(--accent-emerald)", textAlign: "center" }}>
              {resetMsg}
            </div>
          )}
        </div>
      </aside>

      <main className="console-main">{children}</main>
    </div>
  );
}
