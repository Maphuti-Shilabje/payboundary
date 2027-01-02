"use client";

import { useSyncExternalStore } from "react";
import { Monitor, Moon, Sun } from "lucide-react";

const STORAGE_KEY = "color-scheme";
const THEME_EVENT = "payboundary:theme";

export type ColorSchemeChoice = "light" | "light dark" | "dark";

function readChoice(): ColorSchemeChoice {
  try {
    const val = window.localStorage.getItem(STORAGE_KEY);
    if (val === "light" || val === "dark") return val;
  } catch {
    // ignore storage access errors
  }
  return "light dark";
}

function syncMeta(choice: ColorSchemeChoice): void {
  if (typeof document === "undefined") return;
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) meta.setAttribute("content", choice);
}

function subscribeTheme(onStoreChange: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const onChange = () => {
    syncMeta(readChoice());
    onStoreChange();
  };
  window.addEventListener("storage", onChange);
  window.addEventListener(THEME_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(THEME_EVENT, onChange);
  };
}

function getClientSnapshot(): ColorSchemeChoice {
  return readChoice();
}

function getServerSnapshot(): ColorSchemeChoice {
  return "light dark";
}

export function setColorSchemeChoice(next: ColorSchemeChoice): void {
  try {
    if (next === "light dark") {
      window.localStorage.removeItem(STORAGE_KEY);
    } else {
      window.localStorage.setItem(STORAGE_KEY, next);
    }
  } catch {
    // ignore storage access errors
  }
  syncMeta(next);
  window.dispatchEvent(new Event(THEME_EVENT));
}

export function cycleColorScheme(): ColorSchemeChoice {
  const current = readChoice();
  const next: ColorSchemeChoice =
    current === "light" ? "dark" : current === "dark" ? "light dark" : "dark";
  setColorSchemeChoice(next);
  return next;
}

export function ThemeToggle() {
  const scheme = useSyncExternalStore(subscribeTheme, getClientSnapshot, getServerSnapshot);

  return (
    <div className="segmented" role="group" aria-label="Color theme">
      <button
        type="button"
        className="segmented-btn"
        aria-pressed={scheme === "light"}
        aria-label="Light theme"
        title="Light theme"
        onClick={() => setColorSchemeChoice("light")}
      >
        <Sun size={14} aria-hidden="true" />
      </button>
      <button
        type="button"
        className="segmented-btn"
        aria-pressed={scheme === "light dark"}
        aria-label="System theme"
        title="System theme"
        onClick={() => setColorSchemeChoice("light dark")}
      >
        <Monitor size={14} aria-hidden="true" />
      </button>
      <button
        type="button"
        className="segmented-btn"
        aria-pressed={scheme === "dark"}
        aria-label="Dark theme"
        title="Dark theme"
        onClick={() => setColorSchemeChoice("dark")}
      >
        <Moon size={14} aria-hidden="true" />
      </button>
    </div>
  );
}
