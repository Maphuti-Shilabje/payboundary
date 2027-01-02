"use client";

import { useEffect, useId, useRef } from "react";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel: string;
  confirmTone?: "primary" | "danger";
  reasonLabel?: string;
  reasonValue: string;
  onReasonChange: (v: string) => void;
  reasonRequired?: boolean;
  busy?: boolean;
  error?: string | null;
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
  reasonLabel = "Reason for the record",
  reasonValue,
  onReasonChange,
  reasonRequired = false,
  busy = false,
  error = null,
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
    if (open && !dialog.open) dialog.showModal();
    else if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onCancel();
      }}
      onClick={(e) => {
        if (e.target === ref.current && !busy) onCancel();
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
        <div className="modal-body">
          <div>
            <h1 id={titleId} className="modal-title">
              {title}
            </h1>
            <p className="modal-desc" style={{ marginTop: 6 }}>
              {description}
            </p>
          </div>
          {children}
          {error && (
            <div className="alert alert-danger" style={{ marginBlockEnd: 0 }} role="alert">
              <div>{error}</div>
            </div>
          )}
          <div className="field">
            <label htmlFor={reasonId}>{reasonLabel}</label>
            <textarea
              id={reasonId}
              className="input"
              style={{ minHeight: 84, resize: "vertical" }}
              value={reasonValue}
              onChange={(e) => onReasonChange(e.target.value)}
              required={reasonRequired}
              aria-describedby={hintId}
            />
            <span id={hintId} className="hint">
              Stored with your signatory identity and timestamp in the append-only audit log.
            </span>
          </div>
        </div>
        <div className="modal-actions">
          <button
            type="button"
            className="btn"
            autoFocus={confirmTone === "danger"}
            onClick={onCancel}
            disabled={busy}
          >
            Cancel
          </button>
          <button
            type="submit"
            className={`btn ${confirmTone === "danger" ? "btn-danger" : "btn-primary"}`}
            disabled={busy}
          >
            {busy ? "Signing…" : confirmLabel}
          </button>
        </div>
      </form>
    </dialog>
  );
}
