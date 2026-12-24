"use client";

import { ChevronRight } from "lucide-react";
import { statusMeta, type Tone } from "@/lib/format";

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const meta = statusMeta(status);
  return <Badge tone={meta.tone}>{meta.label}</Badge>;
}

export function Badge({
  tone = "neutral",
  dot = true,
  children,
}: {
  tone?: Tone;
  dot?: boolean;
  children: React.ReactNode;
}) {
  return (
    <span className={`badge ${tone === "neutral" ? "" : tone}`}>
      {dot && <span className="dot" aria-hidden="true" />}
      {children}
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
      <nav className="crumbs" aria-label="Breadcrumb">
        {crumbs.map((c, i) => (
          <span key={c} className="row" style={{ gap: 6 }}>
            {i > 0 && <ChevronRight size={12} aria-hidden="true" />}
            <span aria-current={i === crumbs.length - 1 ? "page" : undefined}>{c}</span>
          </span>
        ))}
      </nav>
      <div className="page-title-row">
        <h1 className="page-title">{title}</h1>
        {actions && <div className="page-actions">{actions}</div>}
      </div>
      {description && <p className="page-desc">{description}</p>}
    </header>
  );
}

export function Basis({ kind }: { kind: "measured" | "modeled" }) {
  return (
    <span className={`basis ${kind}`}>
      <span
        aria-hidden="true"
        style={{
          width: 6,
          height: 6,
          borderRadius: kind === "measured" ? "50%" : 1,
          background: "currentColor",
          display: "inline-block",
        }}
      />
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
      {action && <div style={{ marginTop: 8 }}>{action}</div>}
    </div>
  );
}

export function RedactedText({ text }: { text: string }) {
  const parts = text.split(/(<[A-Z_]+_\d+>)/g);
  return (
    <>
      {parts.map((part, i) =>
        /^<[A-Z_]+_\d+>$/.test(part) ? (
          <span key={i} className="token" title="Encrypted in the POPIA vault — never sent to a model">
            {part.slice(1, -1)}
          </span>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  );
}
