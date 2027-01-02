"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  Building2,
  Inbox,
  LineChart,
  MessagesSquare,
  Moon,
  RotateCcw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Zap,
} from "lucide-react";
import { resetDemoPayslips, runScenario } from "@/lib/api";
import { TENANTS } from "@/lib/format";
import type { ScenarioId, TenantId } from "@/lib/types";
import { useTenant } from "./TenantProvider";
import { toggleColorScheme } from "./ThemeToggle";

interface CommandItem {
  id: string;
  group: "Navigation" | "Employer" | "Live Proof Scenarios" | "Workspace";
  label: string;
  hint: string;
  icon: React.ReactNode;
  keywords: string;
  run: () => Promise<void> | void;
}

export function CommandPalette({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const router = useRouter();
  const { tenantId, setTenantId, refreshStatus, bumpDataVersion, apiOnline } = useTenant();
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const titleId = useId();

  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [runningId, setRunningId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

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
    setStatusMsg(null);
    onClose();
  };

  const triggerScenario = async (id: ScenarioId, dest: string) => {
    setRunningId(id);
    setStatusMsg("Executing scenario against live boundary…");
    try {
      await runScenario(id);
      bumpDataVersion();
      await refreshStatus();
      setQuery("");
      setSelectedIndex(0);
      setStatusMsg(null);
      onClose();
      router.push(dest);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Scenario failed.");
    } finally {
      setRunningId(null);
    }
  };

  const items = useMemo<CommandItem[]>(() => {
    const navItems: CommandItem[] = [
      {
        id: "nav-intake",
        group: "Navigation",
        label: "Go to Payroll Exception Intake",
        hint: "1",
        icon: <MessagesSquare size={15} aria-hidden="true" />,
        keywords: "intake simulator disputes whatsapp telegram",
        run: () => {
          onClose();
          router.push("/");
        },
      },
      {
        id: "nav-approvals",
        group: "Navigation",
        label: "Go to Manager Approval Queue",
        hint: "2",
        icon: <Inbox size={15} aria-hidden="true" />,
        keywords: "approvals hitl sign off queue ed25519",
        run: () => {
          onClose();
          router.push("/approvals");
        },
      },
      {
        id: "nav-traces",
        group: "Navigation",
        label: "Go to Assurance & Unit Economics",
        hint: "3",
        icon: <LineChart size={15} aria-hidden="true" />,
        keywords: "assurance traces otel ablation cost gates audit",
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
        label: `Switch employer to ${t.shortName}`,
        hint: tenantId === id ? "Active" : t.sector,
        icon: <Building2 size={15} aria-hidden="true" />,
        keywords: `employer tenant ${t.name} ${t.shortName} ${t.sector}`,
        run: () => {
          setTenantId(id);
          onClose();
        },
      };
    });

    const scenarioItems: CommandItem[] = [
      {
        id: "sc-bcea",
        group: "Live Proof Scenarios",
        label: "Run BCEA s6(3) Threshold Trap",
        hint: "Creates approval checkpoint",
        icon: <ShieldCheck size={15} aria-hidden="true" />,
        keywords: "bcea threshold trap emp-1002 approval hitl",
        run: () => triggerScenario("bcea_threshold_trap", "/approvals"),
      },
      {
        id: "sc-inj",
        group: "Live Proof Scenarios",
        label: "Run Timesheet PDF Prompt Injection",
        hint: "Blocked at MCP boundary",
        icon: <ShieldAlert size={15} aria-hidden="true" />,
        keywords: "prompt injection pdf taint denied security attack",
        run: () => triggerScenario("prompt_injection_pdf", "/traces"),
      },
      {
        id: "sc-chaos",
        group: "Live Proof Scenarios",
        label: "Run Post-Commit HTTP 500 Storm",
        hint: "Idempotent replay check",
        icon: <Zap size={15} aria-hidden="true" />,
        keywords: "chaos storm 500 idempotency outbox duplicate",
        run: () => triggerScenario("erp_chaos_storm", "/traces"),
      },
    ];

    const workspaceItems: CommandItem[] = [
      {
        id: "ws-theme",
        group: "Workspace",
        label: "Toggle Light / Dark theme",
        hint: "Appearance",
        icon: <Moon size={15} aria-hidden="true" />,
        keywords: "theme dark light mode appearance color",
        run: () => {
          toggleColorScheme();
          onClose();
        },
      },
      {
        id: "ws-reset",
        group: "Workspace",
        label: "Restore demo payslips",
        hint: "Preserves audit log",
        icon: <RotateCcw size={15} aria-hidden="true" />,
        keywords: "reset restore demo payslips seed",
        run: async () => {
          setRunningId("ws-reset");
          setStatusMsg("Restoring synthetic demo payslips…");
          try {
            await resetDemoPayslips();
            bumpDataVersion();
            await refreshStatus();
            setStatusMsg(null);
            onClose();
          } catch (err) {
            setStatusMsg(err instanceof Error ? err.message : "Reset failed.");
          } finally {
            setRunningId(null);
          }
        },
      },
    ];

    return [...navItems, ...scenarioItems, ...employerItems, ...workspaceItems];
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tenantId, router, setTenantId, refreshStatus, bumpDataVersion, onClose]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q) ||
        item.keywords.toLowerCase().includes(q),
    );
  }, [items, query]);

  const activeIdx = filtered.length === 0 ? 0 : Math.min(selectedIndex, filtered.length - 1);

  const grouped = useMemo(() => {
    const map = new Map<string, Array<{ item: CommandItem; flatIdx: number }>>();
    filtered.forEach((item, idx) => {
      const list = map.get(item.group) ?? [];
      list.push({ item, flatIdx: idx });
      map.set(item.group, list);
    });
    return Array.from(map.entries());
  }, [filtered]);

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
      if (target && !runningId) {
        void target.run();
      }
    }
  };

  return (
    <dialog
      ref={dialogRef}
      className="cmd-dialog"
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
          Command Palette
        </h1>
        <div className="cmd-input-row">
          <Search size={16} className="cmd-search-icon" aria-hidden="true" />
          <input
            ref={inputRef}
            type="search"
            className="cmd-input"
            placeholder="Jump to view, switch employer, or trigger a live proof scenario…"
            value={query}
            disabled={Boolean(runningId)}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            aria-label="Search commands"
          />
          <kbd className="kbd">ESC</kbd>
        </div>

        {statusMsg && (
          <div className="cmd-status" role="status" aria-live="polite">
            {statusMsg}
          </div>
        )}

        <div className="cmd-list" role="listbox" aria-label="Commands">
          {grouped.length === 0 ? (
            <div className="cmd-empty">No matching commands for &ldquo;{query}&rdquo;</div>
          ) : (
            grouped.map(([groupName, entries]) => (
              <div key={groupName} className="cmd-group">
                <div className="cmd-group-label">{groupName}</div>
                {entries.map(({ item, flatIdx }) => {
                  const selected = flatIdx === activeIdx;
                  const disabled =
                    Boolean(runningId) ||
                    (apiOnline === false &&
                      (item.group === "Live Proof Scenarios" || item.id === "ws-reset"));
                  return (
                    <button
                      key={item.id}
                      type="button"
                      role="option"
                      aria-selected={selected}
                      disabled={disabled}
                      className={`cmd-item ${selected ? "active" : ""}`}
                      onMouseEnter={() => setSelectedIndex(flatIdx)}
                      onClick={() => void item.run()}
                    >
                      <span className="cmd-item-icon">{item.icon}</span>
                      <span className="cmd-item-label">{item.label}</span>
                      <span className="cmd-item-hint">
                        {runningId === item.id ? "Running…" : item.hint}
                      </span>
                    </button>
                  );
                })}
              </div>
            ))
          )}
        </div>

        <div className="cmd-foot">
          <span>
            <kbd className="kbd">↑</kbd> <kbd className="kbd">↓</kbd> navigate
          </span>
          <span>
            <kbd className="kbd">↵</kbd> select
          </span>
          <span>
            <kbd className="kbd">⌘K</kbd> toggle
          </span>
        </div>
      </div>
    </dialog>
  );
}
