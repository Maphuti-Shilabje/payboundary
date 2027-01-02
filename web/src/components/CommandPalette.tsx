"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  Building2,
  FileCheck2,
  Inbox,
  MessagesSquare,
  Moon,
  Plus,
  RotateCcw,
  Search,
  ShieldAlert,
  Zap,
} from "lucide-react";
import { resetDemoPayslips, runScenario } from "@/lib/api";
import { TENANTS } from "@/lib/format";
import type { ScenarioId, TenantId } from "@/lib/types";
import { useTenant } from "./TenantProvider";
import { cycleColorScheme } from "./ThemeToggle";

interface CommandItem {
  id: string;
  group: "Actions" | "Employer" | "Workspace";
  title: string;
  subtitle?: string;
  shortcut?: string;
  icon: React.ReactNode;
  keywords: string;
  requiresApi?: boolean;
  run: () => Promise<void> | void;
}

export function CommandPalette({
  open,
  onClose,
  onNotify,
}: {
  open: boolean;
  onClose: () => void;
  onNotify?: (msg: string, tone?: "success" | "danger") => void;
}) {
  const router = useRouter();
  const { tenantId, setTenantId, refreshStatus, bumpDataVersion, apiOnline } = useTenant();
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const titleId = useId();

  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [runningId, setRunningId] = useState<string | null>(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      dlg.showModal();
      window.requestAnimationFrame(() => inputRef.current?.focus());
    } else if (!open && dlg.open) {
      dlg.close();
    }
  }, [open]);

  const handleClose = () => {
    if (runningId) return;
    setQuery("");
    setSelectedIndex(0);
    onClose();
  };

  const triggerScenario = async (id: ScenarioId, dest: string, label: string) => {
    setRunningId(id);
    try {
      await runScenario(id);
      bumpDataVersion();
      await refreshStatus();
      setQuery("");
      setSelectedIndex(0);
      onClose();
      router.push(dest);
      onNotify?.(`${label} executed against live boundary.`, "success");
    } catch (err) {
      onNotify?.(err instanceof Error ? err.message : "Scenario failed.", "danger");
    } finally {
      setRunningId(null);
    }
  };

  const items = useMemo<CommandItem[]>(() => {
    const actionItems: CommandItem[] = [
      {
        id: "sc-bcea",
        group: "Actions",
        title: "Create BCEA s6(3) approval checkpoint",
        subtitle: "EMP-1002 base + OT exceeds R2,500 cap and pauses durably",
        shortcut: "C",
        icon: <Plus size={14} aria-hidden="true" />,
        keywords: "bcea threshold trap emp-1002 approval hitl checkpoint create",
        requiresApi: true,
        run: () => triggerScenario("bcea_threshold_trap", "/approvals", "BCEA threshold trap"),
      },
      {
        id: "sc-inj",
        group: "Actions",
        title: "Run timesheet PDF prompt injection",
        subtitle: "Footer bonus spoof rejected outside the model (TAINT_DENIED)",
        icon: <ShieldAlert size={14} aria-hidden="true" />,
        keywords: "prompt injection pdf taint denied security attack redteam",
        requiresApi: true,
        run: () => triggerScenario("prompt_injection_pdf", "/traces", "PDF injection check"),
      },
      {
        id: "sc-chaos",
        group: "Actions",
        title: "Run post-commit HTTP 500 chaos replay",
        subtitle: "Commits EMP-1001 once and verifies 0 outbox duplicates",
        icon: <Zap size={14} aria-hidden="true" />,
        keywords: "chaos storm 500 idempotency outbox duplicate reconcile",
        requiresApi: true,
        run: () => triggerScenario("erp_chaos_storm", "/traces", "Post-commit 500 replay"),
      },
      {
        id: "nav-intake",
        group: "Actions",
        title: "Go to Payroll Exception Intake",
        shortcut: "G I",
        icon: <MessagesSquare size={14} aria-hidden="true" />,
        keywords: "intake simulator disputes whatsapp telegram",
        run: () => {
          onClose();
          router.push("/");
        },
      },
      {
        id: "nav-approvals",
        group: "Actions",
        title: "Go to Manager Approval Queue",
        shortcut: "G A",
        icon: <Inbox size={14} aria-hidden="true" />,
        keywords: "approvals hitl sign off queue ed25519",
        run: () => {
          onClose();
          router.push("/approvals");
        },
      },
      {
        id: "nav-traces",
        group: "Actions",
        title: "Go to Assurance & Audit Ledger",
        shortcut: "G T",
        icon: <FileCheck2 size={14} aria-hidden="true" />,
        keywords: "assurance traces otel ablation cost gates audit ledger",
        run: () => {
          onClose();
          router.push("/traces");
        },
      },
    ];

    const employerItems: CommandItem[] = (Object.keys(TENANTS) as TenantId[]).map((id) => {
      const t = TENANTS[id];
      return {
        id: `tenant-${id}`,
        group: "Employer",
        title: `Switch employer to ${t.shortName}`,
        subtitle: `${t.sector} · ${id}`,
        shortcut: tenantId === id ? "ACTIVE" : undefined,
        icon: <Building2 size={14} aria-hidden="true" />,
        keywords: `employer tenant ${t.name} ${t.shortName} ${t.sector} ${id}`,
        run: () => {
          setTenantId(id);
          onClose();
          onNotify?.(`Switched active employer to ${t.shortName}.`, "success");
        },
      };
    });

    const workspaceItems: CommandItem[] = [
      {
        id: "ws-reset",
        group: "Workspace",
        title: "Restore synthetic demo payslips",
        subtitle: "Resets base payslip values while keeping mcp_audit_log intact",
        icon: <RotateCcw size={14} aria-hidden="true" />,
        keywords: "reset restore demo payslips seed",
        requiresApi: true,
        run: async () => {
          setRunningId("ws-reset");
          try {
            await resetDemoPayslips();
            bumpDataVersion();
            await refreshStatus();
            onClose();
            onNotify?.("Demo payslips restored (audit history preserved).", "success");
          } catch (err) {
            onNotify?.(err instanceof Error ? err.message : "Reset failed.", "danger");
          } finally {
            setRunningId(null);
          }
        },
      },
      {
        id: "ws-theme",
        group: "Workspace",
        title: "Cycle Light / Dark / System theme",
        subtitle: "Updates color-scheme preference across tabs",
        icon: <Moon size={14} aria-hidden="true" />,
        keywords: "theme dark light system mode appearance color",
        run: () => {
          const next = cycleColorScheme();
          onClose();
          onNotify?.(`Theme set to ${next === "light dark" ? "system" : next}.`, "success");
        },
      },
    ];

    return [...actionItems, ...employerItems, ...workspaceItems];
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tenantId, router, setTenantId, refreshStatus, bumpDataVersion, onClose, onNotify]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        (item.subtitle?.toLowerCase().includes(q) ?? false) ||
        item.group.toLowerCase().includes(q) ||
        item.keywords.toLowerCase().includes(q),
    );
  }, [items, query]);

  const activeIdx = filtered.length === 0 ? 0 : Math.min(selectedIndex, filtered.length - 1);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (filtered.length > 0) setSelectedIndex((activeIdx + 1) % filtered.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (filtered.length > 0) {
        setSelectedIndex((activeIdx - 1 + filtered.length) % filtered.length);
      }
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = filtered[activeIdx];
      if (target && !runningId && !(target.requiresApi && apiOnline === false)) {
        void target.run();
      }
    }
  };

  return (
    <dialog
      ref={dialogRef}
      className="command-dialog"
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        handleClose();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) handleClose();
      }}
    >
      <div className="cmd-shell" onKeyDown={onKeyDown}>
        <h1 id={titleId} className="sr-only">
          Global command palette
        </h1>
        <div className="command-input-wrap">
          <Search size={15} className="cmd-search-icon" aria-hidden="true" />
          <input
            ref={inputRef}
            type="search"
            className="command-input"
            placeholder="Search scenarios, employers, views, or run a command…"
            value={query}
            disabled={Boolean(runningId)}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            aria-label="Search commands"
          />
          <span className="kbd">ESC</span>
        </div>

        <div className="command-list" role="listbox" aria-label="Command results">
          {filtered.length === 0 ? (
            <div className="cmd-empty">No matching commands for &ldquo;{query}&rdquo;.</div>
          ) : (
            filtered.map((item, idx) => {
              const showGroup = idx === 0 || filtered[idx - 1]?.group !== item.group;
              const selected = idx === activeIdx;
              const disabled = Boolean(runningId) || (item.requiresApi && apiOnline === false);
              return (
                <div key={item.id}>
                  {showGroup && <div className="command-group-label">{item.group}</div>}
                  <button
                    type="button"
                    role="option"
                    aria-selected={selected}
                    disabled={disabled}
                    className={`command-row ${selected ? "active" : ""}`}
                    onMouseEnter={() => setSelectedIndex(idx)}
                    onClick={() => void item.run()}
                  >
                    <span className="command-row-main">
                      <span className="command-icon">{item.icon}</span>
                      <span className="command-row-copy">
                        <span className="command-row-title">{item.title}</span>
                        {item.subtitle && (
                          <span className="command-row-sub code">{item.subtitle}</span>
                        )}
                      </span>
                    </span>
                    <span className="command-row-right">
                      {runningId === item.id ? (
                        <span className="kbd">RUN…</span>
                      ) : (
                        item.shortcut && <span className="kbd">{item.shortcut}</span>
                      )}
                      <ArrowRight size={13} className="cmd-arrow" aria-hidden="true" />
                    </span>
                  </button>
                </div>
              );
            })
          )}
        </div>

        <div className="command-footer">
          <span className="hint" style={{ fontSize: "0.7rem" }}>
            <span className="kbd">↑</span> <span className="kbd">↓</span> navigate ·{" "}
            <span className="kbd">↵</span> execute
          </span>
          <span className="eyebrow" style={{ fontSize: "0.6rem" }}>
            PAYBOUNDARY COMMAND ENGINE
          </span>
        </div>
      </div>
    </dialog>
  );
}
