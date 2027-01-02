"use client";

import { useSyncExternalStore } from "react";
import { Monitor, Moon, Sun } from "lucide-react";

const STORAGE_KEY = "color-scheme";
const THEME_EVENT = "payboundary:theme";

export type ThemeChoice = "light" | "system" | "dark";

function readChoice(): ThemeChoice {
  try {
    const val = window.localStorage.getItem(STORAGE_KEY);
    if (val === "light" || val === "system" || val === "dark") return val;
  } catch {
    // ignore storage errors
  }
  return "dark";
}

function syncMeta(choice: ThemeChoice): void {
  if (typeof document === "undefined") return;
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (!meta) return;
  meta.setAttribute("content", choice === "system" ? "light dark" : choice);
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

function getClientSnapshot(): ThemeChoice {
  return readChoice();
}

function getServerSnapshot(): ThemeChoice {
  return "dark";
}

export function setThemeChoice(next: ThemeChoice): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // ignore storage errors
  }
  syncMeta(next);
  window.dispatchEvent(new Event(THEME_EVENT));
}

export function toggleColorScheme(): ThemeChoice {
  const current = readChoice();
  const next: ThemeChoice = current === "light" ? "dark" : "light";
  setThemeChoice(next);
  return next;
}

export function ThemeToggle() {
  const choice = useSyncExternalStore(subscribeTheme, getClientSnapshot, getServerSnapshot);

  return (
    <div className="theme-segmented" role="group" aria-label="Color theme">
      <button
        type="button"
        className="theme-seg-btn"
        aria-pressed={choice === "light"}
        aria-label="Light theme"
        title="Light theme"
        onClick={() => setThemeChoice("light")}
      >
        <Sun size={14} strokeWidth={1.9} aria-hidden="true" />
      </button>
      <button
        type="button"
        className="theme-seg-btn"
        aria-pressed={choice === "system"}
        aria-label="System theme"
        title="Follow system theme"
        onClick={() => setThemeChoice("system")}
      >
        <Monitor size={14} strokeWidth={1.9} aria-hidden="true" />
      </button>
      <button
        type="button"
        className="theme-seg-btn"
        aria-pressed={choice === "dark"}
        aria-label="Dark theme"
        title="Dark theme"
        onClick={() => setThemeChoice("dark")}
      >
        <Moon size={14} strokeWidth={1.9} aria-hidden="true" />
      </button>
    </div>
  );
}
