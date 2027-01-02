"use client";

import { ChevronRight, Lock } from "lucide-react";
import { formatZar, statusMeta, type Tone } from "@/lib/format";

function toneToClass(tone: Tone): string {
  switch (tone) {
    case "pos":
    case "brand":
      return "jade";
    case "warn":
      return "amber";
    case "crit":
      return "oxblood";
    default:
      return "neutral";
  }
}

/** Quiet inline dot + text indicator for dense tables and timelines. */
export function StatusInline({ status }: { status: string | null | undefined }) {
  const meta = statusMeta(status);
  const cls = toneToClass(meta.tone);
  return (
    <span className={`status-inline ${cls === "neutral" ? "" : `status-${cls}`}`}>
      <span className="status-dot" aria-hidden="true" />
      {meta.label}
    </span>
  );
}

/** Precision hairline technical tag reserved for focal header states. */
export function StatusBadge({ status }: { status: string | null | undefined }) {
  const meta = statusMeta(status);
  return <Badge tone={meta.tone}>{meta.label}</Badge>;
}

export function Badge({
  tone = "neutral",
  dot = true,
  icon,
  children,
}: {
  tone?: Tone;
  dot?: boolean;
  icon?: React.ReactNode;
  children: React.ReactNode;
}) {
  const cls = toneToClass(tone);
  return (
    <span className={`tag ${cls === "neutral" ? "" : `tag-${cls}`}`}>
      {icon ? (
        <span className="badge-icon" aria-hidden="true">
          {icon}
        </span>
      ) : (
        dot && <span className="tag-dot" aria-hidden="true" />
      )}
      {children}
    </span>
  );
}

export function Money({
  value,
  signed = false,
  className = "",
}: {
  value: string | number | null | undefined;
  signed?: boolean;
  className?: string;
}) {
  const formatted = formatZar(value, signed);
  const dotIdx = formatted.lastIndexOf(".");
  if (dotIdx === -1) {
    return <span className={`money num ${className}`}>{formatted}</span>;
  }
  return (
    <span className={`money num ${className}`}>
      <span>{formatted.slice(0, dotIdx)}</span>
      <span className="cents">{formatted.slice(dotIdx)}</span>
    </span>
  );
}

export function PageHeader({
  crumbs,
  title,
  description,
  actions,
}: {
  crumbs: string[];
  title: string;
  description?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <header className="page-head">
      {crumbs.length > 0 && (
        <nav className="crumbs" aria-label="Breadcrumb">
          {crumbs.map((c, i) => (
            <span key={c} className="row" style={{ gap: 6 }}>
              {i > 0 && <ChevronRight size={12} aria-hidden="true" />}
              <span aria-current={i === crumbs.length - 1 ? "page" : undefined}>{c}</span>
            </span>
          ))}
        </nav>
      )}
      <div className="page-title-row">
        <div className="page-title-group">
          <h1 className="page-title">{title}</h1>
          {description && <p className="page-desc">{description}</p>}
        </div>
        {actions && <div className="page-actions">{actions}</div>}
      </div>
    </header>
  );
}

export function Basis({ kind }: { kind: "measured" | "modeled" }) {
  return (
    <span className={`basis ${kind}`}>
      <span className="basis-swatch" aria-hidden="true" />
      {kind === "measured" ? "Measured" : "Modeled"}
    </span>
  );
}

export function EmptyState({
  icon,
  title,
  children,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty-icon">{icon}</div>
      <div className="empty-title">{title}</div>
      {children && <p>{children}</p>}
      {action && <div className="empty-actions">{action}</div>}
    </div>
  );
}

export function RedactedText({ text }: { text: string }) {
  const parts = text.split(/(<[A-Z_]+_\d+>)/g);
  return (
    <>
      {parts.map((part, i) =>
        /^<[A-Z_]+_\d+>$/.test(part) ? (
          <span
            key={i}
            className="token"
            title="Encrypted in the POPIA vault — never sent to a model"
          >
            <Lock size={10} strokeWidth={2.2} aria-hidden="true" />
            {part.slice(1, -1)}
          </span>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  );
}
