"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { checkHealth, listHitlApprovals, mintDemoToken } from "@/lib/api";
import type { HealthResponse, TenantId } from "@/lib/types";

interface TenantContextValue {
  tenantId: TenantId;
  setTenantId: (id: TenantId) => void;
  token: string | null;
  managerId: string | null;
  authError: string | null;
  apiOnline: boolean | null;
  health: HealthResponse | null;
  pendingCount: number;
  dataVersion: number;
  bumpDataVersion: () => void;
  refreshStatus: () => Promise<void>;
}

const TenantContext = createContext<TenantContextValue | null>(null);

export function TenantProvider({ children }: { children: React.ReactNode }) {
  const [tenantId, setTenantId] = useState<TenantId>("tenant_logistics_za");
  const [token, setToken] = useState<string | null>(null);
  const [managerId, setManagerId] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [pendingCount, setPendingCount] = useState<number>(0);
  const [dataVersion, setDataVersion] = useState<number>(0);

  const bumpDataVersion = useCallback(() => {
    setDataVersion((v) => v + 1);
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const h = await checkHealth();
      setHealth(h);
      setApiOnline(true);
    } catch {
      setApiOnline(false);
      setHealth(null);
      setToken(null);
      setManagerId(null);
      return;
    }

    try {
      const demo = await mintDemoToken(tenantId);
      setToken(demo.token);
      setManagerId(demo.manager_id);
      setAuthError(null);

      const q = await listHitlApprovals(demo.token, "PENDING");
      setPendingCount(q.approvals.length);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Unable to authenticate manager");
    }
  }, [tenantId]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const h = await checkHealth();
        if (!active) return;
        setHealth(h);
        setApiOnline(true);
      } catch {
        if (!active) return;
        setHealth(null);
        setApiOnline(false);
        return;
      }

      try {
        const demo = await mintDemoToken(tenantId);
        if (!active) return;
        setToken(demo.token);
        setManagerId(demo.manager_id);
        setAuthError(null);
        const q = await listHitlApprovals(demo.token, "PENDING");
        if (!active) return;
        setPendingCount(q.approvals.length);
      } catch (err) {
        if (!active) return;
        setAuthError(err instanceof Error ? err.message : "Unable to authenticate manager");
      }
    })();

    return () => {
      active = false;
    };
  }, [tenantId]);

  useEffect(() => {
    if (apiOnline !== false) return;
    const id = window.setInterval(() => {
      void refreshStatus();
    }, 4000);
    return () => window.clearInterval(id);
  }, [apiOnline, refreshStatus]);

  useEffect(() => {
    const onFocus = () => {
      if (apiOnline !== true) {
        void refreshStatus();
      }
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [apiOnline, refreshStatus]);

  return (
    <TenantContext.Provider
      value={{
        tenantId,
        setTenantId,
        token,
        managerId,
        authError,
        apiOnline,
        health,
        pendingCount,
        dataVersion,
        bumpDataVersion,
        refreshStatus,
      }}
    >
      {children}
    </TenantContext.Provider>
  );
}

export function useTenant() {
  const ctx = useContext(TenantContext);
  if (!ctx) {
    throw new Error("useTenant must be used inside TenantProvider");
  }
  return ctx;
}
