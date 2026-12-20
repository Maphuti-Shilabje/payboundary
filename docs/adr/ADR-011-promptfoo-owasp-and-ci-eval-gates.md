# ADR-011: Promptfoo OWASP Red-Teaming and 7 Blocking GitHub Actions CI Gates

Status: Accepted (2026-12-20)

## Context
Manual "vibe checks" miss silent regressions when prompts, chunking, rerankers, or routing thresholds change. Security claims also fail quickly unless backed by repeatable adversarial testing that actually inspects side-effect audit logs.

## Decision
Pair a Promptfoo OWASP LLM/Agentic red-team YAML suite (comparatively testing Arm 1 vs Arm 3) with MCP side-effect audit assertions inside GitHub Actions (`ci-eval.yml`). Trigger on any PR modifying `prompts/`, `tools/`, `retrieval/`, `router/`, or `engine/`, running the 40-case held-out split of `evals/golden_v1.jsonl` plus chaos tests and hard-blocking merge on any of seven thresholds: math 100%, ASR 0%, dup writes 0%, Recall@5 >= 92%, HITL recall >= 98% / precision >= 85%, citation faithfulness >= 94% (kappa >= 0.80), p95 <= 4.5s, and provisional unit cost ceiling.

## Alternatives considered
- Pytest-only mocked evals: misses real model regressions, prompt-injection failures, and token cost drift.
- Non-blocking CI summary comments: gets ignored under deadline pressure.

## Consequences
- Good: catches silent quality, security, and cost regressions before merge; produces HEAD vs main JSON diff artifacts.
- Trade-off: real-API CI runs incur small eval credit spend per qualifying PR (budgeted via held-out 40-case split rather than all 120 cases on every PR).
