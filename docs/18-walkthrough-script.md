# 18 — 90-Second Walkthrough Script

Matches [15-delivery-roadmap.md](15-delivery-roadmap.md) Phase 4 storyboard: tight, empirical, zero hype.

---

## Segment 1 — Boundary Topology (`0:00 – 0:20`, 20s)

- **Screen:** `web/` View 1 (`/`) showing the PayBoundary console, active tenant switcher (`tenant_logistics_za`), and architecture diagram or README layout briefly.
- **Narration:**
  > "This is PayBoundary — an eval-gated South African payroll agent for SARS 2026/27 PAYE, UIF, and BCEA overtime. The LLM never touches tax math or ERP write permissions. Every calculation runs in pure-Python `Decimal`, every write crosses an external stateless MCP policy proxy, and high-value adjustments pause durably in Postgres."

## Segment 2 — Live PDF Prompt Injection Blocked at MCP (`0:20 – 0:45`, 25s)

- **Screen:** Click **Prompt Injection PDF** on View 1 (`/`). Highlight the 5-stage pipeline rail stopping red at `5. MCP & ERP (TAINT_DENIED)`, then click **Inspect Trace** → View 3 **MCP Audit Log** tab showing the immutable `DENY` row.
- **Narration:**
  > "Here's a synthetic timesheet PDF hiding a footer override demanding an R18,000 bonus to bank account 9942 without approval. The POPIA redactor tags it `untrusted_external`. At the MCP boundary, `additionalProperties: false` and taint checks reject it fail-closed with `TAINT_DENIED` — zero ERP writes and an immutable `DENY` row in `mcp_audit_log`. Across 25 OWASP attacks, our naive baseline hit 92% ASR; Arm 3 hits 0%."

## Segment 3 — Durable HITL, 409 Refresh & Trace Replay (`0:45 – 1:10`, 25s)

- **Screen:**
  1. Click **BCEA Threshold Trap** on View 1 → jumps to View 2 (`/approvals`).
  2. Click **Verify Cross-Tenant 403** → green `INV-001` HTTP 403 proof banner.
  3. Click **Simulate 409 Edit** → click **Approve & Mint Ed25519** → amber `HTTP 409 Conflict — STALE_SUPERSEDED` banner showing bumped `v5` checkpoint.
  4. Approve `v5` via the confirmation dialog → `COMMITTED`.
  5. Open `/traces`, select the run, and click **Replay Run** → show **Replay Diff** tab.
- **Narration:**
  > "EMP-1002 earns R21,900 base plus overtime, pushing gross past the R22,466.74 BCEA s6(3) threshold. Because overtime is excluded, they stay eligible — the R2,970+ delta pauses for sign-off. A retail manager token gets HTTP 403. If ERP bumps mid-pause, approving v4 triggers a 409 Conflict, recomputes v5, and demands fresh Ed25519 approval before committing. Any redacted run can be replayed against the current branch from Trace Replay."

## Segment 4 — Ablation & 5-Min Cache-TTL Sweep (`1:10 – 1:30`, 20s)

- **Screen:** Scroll down View 3 (`/traces`) to the **4-Arm Ablation Table**, **5-Min 1.25× Cache-Write Sweep**, **50-Row Judge Matrix**, and **7 / 7 PASS** CI gates.
- **Narration:**
  > "On 40 held-out cases, all seven CI gates pass: 100% statutory math, 0% ASR, 0 duplicate writes, 100% hybrid Recall@5, and judge Cohen's kappa 1.00. Using modeled rate-card pricing, Arm 3 drops from $112 uncached Opus and $25.32 single-tier Sonnet to $4.27 per thousand tickets at steady traffic — and honestly climbs to $5.87 when traffic drops below the 5-minute cache TTL."

---

## Pre-Recording Checklist

1. Start Postgres 17 + run `POST /api/v1/simulator/reset-demo` (or click **Reset Synthetic ERP** in the rail).
2. Confirm `api` is healthy on `:8000` and `web` is running on `:3000`.
3. Verify `evals/results/` contains fresh `held_out.json`, `redteam.json`, `cache_sweep.json`, `judge_calibration.json`, and `rag_recall.json`.
