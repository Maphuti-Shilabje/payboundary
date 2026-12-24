"use client";

import { useId, useRef } from "react";

export interface TabItem {
  id: string;
  label: string;
  badge?: number;
  content: React.ReactNode;
}

export function TabPanels({
  label,
  tabs,
  activeId,
  onChange,
}: {
  label: string;
  tabs: TabItem[];
  activeId: string;
  onChange: (id: string) => void;
}) {
  const baseId = useId();
  const btnRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const handleKeyDown = (idx: number, e: React.KeyboardEvent<HTMLButtonElement>) => {
    let nextIdx = -1;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % tabs.length;
    if (e.key === "ArrowLeft") nextIdx = (idx - 1 + tabs.length) % tabs.length;
    if (e.key === "Home") nextIdx = 0;
    if (e.key === "End") nextIdx = tabs.length - 1;
    if (nextIdx >= 0) {
      e.preventDefault();
      onChange(tabs[nextIdx].id);
      btnRefs.current[nextIdx]?.focus();
    }
  };

  return (
    <div>
      <div className="tablist" role="tablist" aria-label={label}>
        {tabs.map((tab, idx) => {
          const selected = tab.id === activeId;
          return (
            <button
              key={tab.id}
              ref={(el) => {
                btnRefs.current[idx] = el;
              }}
              type="button"
              role="tab"
              id={`${baseId}-tab-${tab.id}`}
              aria-selected={selected}
              aria-controls={`${baseId}-panel-${tab.id}`}
              tabIndex={selected ? 0 : -1}
              className="tab-btn"
              onClick={() => onChange(tab.id)}
              onKeyDown={(e) => handleKeyDown(idx, e)}
            >
              {tab.label}
              {typeof tab.badge === "number" && (
                <span className="pill" style={{ padding: "1px 7px", fontSize: "0.68rem" }}>
                  {tab.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>
      {tabs.map((tab) => {
        const selected = tab.id === activeId;
        return (
          <div
            key={tab.id}
            role="tabpanel"
            id={`${baseId}-panel-${tab.id}`}
            aria-labelledby={`${baseId}-tab-${tab.id}`}
            hidden={!selected}
          >
            {tab.content}
          </div>
        );
      })}
    </div>
  );
}
