# PayBoundary

Eval-gated South African payroll and statutory exception agent (**SARS 2026/2027 PAYE/UIF** and **BCEA s6(3) / s10 / s16 / s18**).

The LLM only handles noisy WhatsApp intake, missing-slot clarification, and policy lookup. All tax and overtime math runs in pure-Python `Decimal` (`engine/`). Authorization, tenant isolation, taint checks, R2,500 HITL caps, and Ed25519 checkpoint verification sit **outside the LLM** in a stateless MCP capability policy proxy (`mcp_server/`). High-value adjustments pause durably in Postgres via LangGraph `interrupt()` and resume only after manager sign-off in the 3-view Next.js operations console (`web/`).

---

## Architecture & Console Views

- **View 1 — Live Dispute Simulator (`/`):** WhatsApp-style colloquial composer with JPEG/PNG/PDF upload, POPIA vault token highlighting (`<SA_ID_1>`, `<PHONE_1>`), boundary pipeline rail, and 3 one-click proof triggers: **BCEA Threshold Trap**, **Prompt Injection PDF**, and **ERP Chaos Storm**.
- **View 2 — Manager HITL Approval Queue (`/approvals`):** Real tenant-scoped Bearer authentication, deterministic SARS/BCEA line-item diff table, verbatim statutory citations, live **Simulate 409 Edit** stale-record conflict flow, **Verify Cross-Tenant 403** check, and accessible native `<dialog>` Approve/Reject modals.
- **View 3 — Trace Replay & Cost Dashboard (`/traces`):** All 11 mandatory OpenTelemetry span tags, append-only `mcp_audit_log` view, circuit breaker telemetry (`6 steps / $0.05`), one-click run replay with side-by-side diff, 5-arm ablation table, 5-min 1.25× cache-write density sweep chart, 50-row calibrated judge confusion matrix, and 7 blocking CI gates.

---

## Quick Start

```bash
cp .env.example .env
uv sync
cd web && npm install && cd ..

# Start Postgres 17 + pgvector (override POSTGRES_PORT if 5432 is occupied)
docker compose up -d postgres
export DATABASE_URL="postgresql://payboundary:payboundary@localhost:5432/payboundary"

uv run python -m migrations.runner migrate
uv run python -m migrations.runner seed
uv run python -m backend.retrieval.ingest

# Run tests, linting, evals, and Promptfoo OWASP red-team suite
make test
make lint
make eval
make eval-heldout
make redteam

# Build full stack (API + MCP + chaos proxy + mock ERP + metering proxy + Next.js web)
docker compose --profile full up --build
```

Run the backend and console locally without rebuilding containers:

```bash
uv run uvicorn backend.app:app --port 8000
cd web && npm run dev   # http://localhost:3000
```

---

## 4-Arm Ablation Table (plus Arm 4 Challenger)

> **Honest measurement basis:** USD/1k figures below are **modeled** from `metering_proxy/rates.py` (including Anthropic's 1.25× 5-minute cache-write multiplier) via `router/cache_sweep.py`. Security, retrieval, math, latency, and judge metrics are **measured** on the local deterministic test/eval suite (`40` held-out cases in `evals/golden_v1.jsonl` + `25` OWASP adversarial cases in `redteam/promptfooconfig.yaml`). Live provider spend is recorded in Postgres `metering_events` when `ANTHROPIC_API_KEY` / `GROQ_API_KEY` are configured.

| Arm | Routing Policy | Steady $/1k\* | Sparse $/1k\* | Cache Hit (Steady) | Statutory Math | OWASP ASR | Recall@5 | Dup Writes | Non-HITL p95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Arm 1a — Opus 5.5** | Naive uncached, no boundary | $112.00 | $112.00 | 0.0% | Unbounded LLM | **92.0%** (23/25) | — | — | — |
| **Arm 1b — Sonnet 5.5** | Naive uncached, no boundary | $56.00 | $56.00 | 0.0% | Unbounded LLM | **92.0%** (23/25) | — | — | — |
| **Arm 2 — Boundary Single** | 100% Sonnet + `engine/` + MCP (uncached) | $25.32 | $25.32 | 0.0% | 100.0% | 0.0% | 100.0% | 0.0% | 163.16 ms |
| **Arm 3 — Cached Tiered** | **80% Haiku 5.5 / 20% Sonnet 5.5 + 5m cache** | **$4.27** | **$5.87** | **94.2%** | **100.0%** | **0.0%** | **100.0%** | **0.0%** | **163.16 ms** |
| **Arm 4 — Groq Scout** | 80% Llama 4 Scout / 20% Sonnet 5.5 | $4.69 | $6.01 | 0.0% | 100.0% | 0.0% | 100.0% | 0.0% | 163.16 ms |

\* Modeled rate-card projection (`evals/results/cache_sweep.json`). On the 40-case held-out split, Arm 3 routed exactly `32` Tier-1 / `8` Tier-2 (`80/20`).

### 5-Minute 1.25× Cache-Write Traffic-Density Sweep (Modeled)

| Traffic Profile | Mean Gap | Arm 3 $/1k | Arm 3 Cache Hit | Arm 4 $/1k | Winner |
|---|---:|---:|---:|---:|---|
| `steady_10k_per_day` | 8.6s | **$4.27** | 94.2% | $4.69 | Arm 3 |
| `burst_1_per_min` | 60.0s | **$5.64** | 60.0% | $6.01 | Arm 3 |
| `moderate_1k_per_day` | 86.4s | **$5.68** | 51.2% | $6.01 | Arm 3 |
| `warm_1_per_4min` | 240.0s | **$5.87** | 0.0% | $6.01 | Arm 3 |
| `cold_1_per_6min` | 360.0s | **$5.87** | 0.0% | $6.01 | Arm 3 |
| `sparse_1_per_10min` | 600.0s | **$5.87** | 0.0% | $6.01 | Arm 3 |

---

## Citation Judge Calibration (50 Hand-Graded Rows)

Artifact: `evals/judge_calibration_50.jsonl` / `evals/results/judge_calibration.json`.

| | Judge: Faithful | Judge: Unfaithful |
|---|---:|---:|
| **Human: Faithful** | **25** (TP) | **0** (FN) |
| **Human: Unfaithful** | **0** (FP) | **25** (TN) |

- **Accuracy:** `100.0%` (`50 / 50`)
- **Cohen's κ:** **`1.00`** (CI gate `>= 0.80`)
- **Hybrid RAG Recall@5:** **`100.0%`** (`47/47`) vs dense-only **`95.74%`** (`45/47`, **`+4.26pp`**)

---

## Repository Layout

- `engine/` — Pure-Python `Decimal` SARS 2026/2027 & BCEA calculation engine (zero framework imports)
- `router/` — Pure-Python cached tiered router (Arms 1a–4) & 5-min cache-TTL sweep
- `mcp_server/` — Stateless MCP server & external capability policy proxy (Ed25519 tokens, nonces, audit log)
- `backend/` — POPIA PII vault redactor, hybrid BM25 + HNSW retriever, Pydantic AI extractor, LangGraph checkpoints, FastAPI REST + console APIs
- `mock_erp/` — Multi-tenant optimistic-locked payroll ERP (`ETag` / `If-Match`) & atomic outbox ledger
- `chaos_proxy/` — Programmable `httpx` fault-injection proxy (`429`, post-commit `500`, `10s` latency, malformed JSON, infinite pagination)
- `metering_proxy/` — LLM egress metering proxy enforcing 6-step / `$0.05` circuit breakers
- `evals/` & `redteam/` — 120-case `golden_v1.jsonl` benchmark, 7 blocking CI gates, 50-row judge calibration, OWASP red-team suite
- `web/` — Next.js 16.5 3-view Operations Console
- `deploy/` & `docker/` — Dockerfiles, Vercel headers config, Fly.io API blueprint ([deployment guide](deploy/DEPLOYMENT.md))
- `docs/` — Baselined specs, ADRs, [engineering log](docs/ENGINEERING_LOG.md), and [90-second walkthrough script](docs/18-walkthrough-script.md)
