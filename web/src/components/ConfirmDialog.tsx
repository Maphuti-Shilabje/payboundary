"use client";

import { useEffect, useId, useRef } from "react";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel: string;
  confirmTone?: "emerald" | "danger" | "primary";
  reasonLabel?: string;
  reasonValue: string;
  onReasonChange: (v: string) => void;
  reasonRequired?: boolean;
  busy?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
  children?: React.ReactNode;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  confirmTone = "primary",
  reasonLabel = "Decision reason (recorded in audit trail)",
  reasonValue,
  onReasonChange,
  reasonRequired = false,
  busy = false,
  onCancel,
  onConfirm,
  children,
}: ConfirmDialogProps) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const reasonId = useId();
  const hintId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  const confirmClass =
    confirmTone === "emerald"
      ? "btn btn-emerald"
      : confirmTone === "danger"
        ? "btn btn-danger"
        : "btn btn-primary";

  return (
    <dialog
      ref={ref}
      className="pb-dialog"
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onCancel();
      }}
      onClick={(e) => {
        if (e.target === ref.current && !busy) {
          onCancel();
        }
      }}
    >
      <form
        method="dialog"
        onSubmit={(e) => {
          e.preventDefault();
          if (reasonRequired && !reasonValue.trim()) return;
          onConfirm();
        }}
      >
        <div className="dialog-body">
          <h1 id={titleId} className="dialog-title">
            {title}
          </h1>
          <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--ink-secondary)" }}>
            {description}
          </p>
          {children}
          <div className="field">
            <label htmlFor={reasonId}>{reasonLabel}</label>
            <textarea
              id={reasonId}
              className="textarea"
              style={{ minHeight: "82px" }}
              value={reasonValue}
              onChange={(e) => onReasonChange(e.target.value)}
              required={reasonRequired}
              aria-describedby={hintId}
              placeholder="e.g. Verified signed depot timesheet against shift log"
            />
            <span id={hintId} className="field-hint">
              Stored with manager identity and checkpoint nonce in Postgres.
            </span>
          </div>
        </div>
        <div className="dialog-actions">
          <button type="button" className="btn btn-ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className={confirmClass} disabled={busy}>
            {busy ? "Processing…" : confirmLabel}
          </button>
        </div>
      </form>
    </dialog>
  );
}
