# Contributing & Commit Strategy

PayBoundary uses trunk-based development with short-lived branches, atomic Conventional Commits, and CI-gated pull requests. Every rule here ties back to the project constraints in [docs/01-product-requirements.md](docs/01-product-requirements.md) and the test checklist in [docs/11-test-strategy.md](docs/11-test-strategy.md).

## 1. Branching model

- `main` stays green and deployable. Qualifying pull requests run `ci-eval.yml` and block merge if any of the 7 eval/security gates fail.
- Use short-lived topic branches merged via pull request:
  - `docs/<topic>` — architecture, specs, ADRs, runbooks
  - `feat/<topic>` — new subsystem or capability slice
  - `fix/<topic>` — bug fixes and post-mortem remediations
  - `eval/<topic>` — golden dataset additions, calibration sets, ablation runs
  - `chore/<topic>` — tooling, Docker, CI, dependencies
- Keep commits small and logically atomic. Do not leave chains of `wip` commits on `main`; squash only when individual commits do not represent a meaningful step (keep failing-to-fixing post-mortem commits intact so history stays auditable).

## 2. Commit message format

Follow Conventional Commits:

```text
<type>(<scope>): <short imperative summary>
```

Allowed types: `docs`, `feat`, `fix`, `test`, `eval`, `sec`, `refactor`, `ci`, `chore`.

Allowed scopes: `docs`, `engine`, `mcp`, `rag`, `router`, `orchestrator`, `intake`, `erp`, `chaos`, `metering`, `web`, `evals`, `ci`, `infra`.

Examples:
- `docs: baseline PayBoundary specs, ADRs, and rendered diagrams`
- `test(engine): add BCEA s6(3) threshold trap and UIF ceiling unit tests`
- `sec(mcp): block tainted writes and require Ed25519 checkpoint token above R2,500`
- `eval(evals): add 50-row human judge calibration set and HEAD vs main diff`

Keep commit messages short, plain, and human — one-line summary only, no jargon or paragraphs.

For non-trivial commits, mention a requirement ID (like `FR-MCP-004` or `BR-006`) only when it helps.

## 3. PayBoundary commit rules

1. Test-first on invariants: write failing unit, SQL-lock, or MCP-security assertions before delegating scaffolding or writing implementation code.
2. No eval-free commits on AI paths: any change touching `prompts/`, `tools/`, `retrieval/`, `router/`, or `engine/` must run `make eval`, include or upload the `HEAD` vs `main` JSON diff artifact, and pass all 7 gates in `ci-eval.yml`.
3. No prompt-patching of math or security bugs (C-004): do not fix calculation errors or authorization bypasses by adding warning text to a system prompt. Move the rule into pure Python or the MCP policy proxy and include a failing-closed regression test.
4. Traceable failure-to-fix history: for the four required `docs/ENGINEERING_LOG.md` post-mortems (cache prefix invalidation, BCEA threshold false denial, indirect injection via PDF footer, duplicate webhook double-payout under chaos), record the failing commit hash, Langfuse trace evidence, and fixing commit hash.
5. Manual review of AI-assisted diffs (C-005 / NFR-SEC-006): review every coding-agent diff touching `mcp_server/`, `engine/`, `migrations/`, `evals/`, auth, Postgres locks, or Promptfoo assertions line by line using the checklist in [docs/11-test-strategy.md](docs/11-test-strategy.md) §5. Log at least two real caught coding-agent bugs in `docs/ENGINEERING_LOG.md`.

## 4. What never gets committed

- Raw local reference PDFs (ignored via `.gitignore`).
- `.env`, `.env.local`, API keys, WhatsApp secrets, Ed25519 private keys, and `pii_vault` encryption keys.
- Real employee PII or production payroll records (synthetic fixtures only).
- Build artifacts and local virtualenvs (`node_modules/`, `.next/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`).

## 5. Recommended commit sequence

Start with one clean documentation baseline commit, then work in small vertical slices per roadmap phase ([docs/15-delivery-roadmap.md](docs/15-delivery-roadmap.md)):

1. `docs: baseline PayBoundary specs, ADRs, and rendered diagrams` (`.gitignore`, `CONTRIBUTING.md`, `docs/*.md`, `docs/adr/*.md`, `docs/diagrams/*`)
2. `chore(infra): scaffold monorepo and docker-compose local stack`
3. `test(engine): add SARS 2026/2027 and BCEA s6(3)/s10/s16/s18 oracle tests`
4. `feat(engine): implement pure-Python Decimal statutory engine`
5. `feat(erp): add Postgres 17 schema, pgvector extension, and two-tenant seed`
6. `feat(metering): add local HTTP metering proxy with 6-step and $0.05 breakers`
7. `eval(evals): add first 60 golden cases and record Arm 1 baseline`
8. Continue slice by slice through Phases 2–4 (hybrid RAG, extraction/LangGraph, MCP boundary, WhatsApp webhook, chaos proxy, Promptfoo, remaining 60 cases, judge calibration, tiered router + Arm 4, 7 CI gates, 3-view Next.js console, deployment, `docs/ENGINEERING_LOG.md`).
