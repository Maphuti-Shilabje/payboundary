# ADR-007: Pure-Python 80/20 Cached Tiered Router and 4-Arm Ablation

Status: Accepted (2026-12-20)

## Context
Running uncached frontier models on every turn inflates spend unnecessarily, yet switching blindly to a cheap model can hurt noisy multimodal extraction and complex multi-hop policy reasoning. We also need controlled evidence rather than guesses about whether cached Haiku 5.5 beats uncached open-weight inference.

## Decision
Build `router/` in pure, framework-free Python with dependency injection supporting four ablation arms on the identical 120-case golden suite:
- Arm 1a / 1b: uncached Opus 5.5 / Sonnet 5.5 naive baselines (in-context math, dense-only RAG, prompt-only guardrails).
- Arm 2: deterministic boundary + hybrid RAG on uncached Sonnet 5.5 (isolates architecture from routing).
- Arm 3: 80/20 cached tiered routing (cached Haiku 5.5 for standard triage/extraction, cached Sonnet 5.5 for complex/low-confidence escalation).
- Arm 4: Groq Llama 4 Scout (uncached serverless open-weight) replacing Haiku 5.5 + 20% cached Sonnet 5.5.

Isolate static system/policy/tool prefixes above explicit cache breakpoints and dynamic ticket fields below them.

## Alternatives considered
- Single frontier model for everything: simplest, too costly per 1,000 tickets.
- LiteLLM SaaS router: adds an external dependency/proxy layer when we already run a local HTTP metering proxy.
- Mandatory LoRA fine-tuning: high GPU/dataset variance for core build scope; kept as an optional future experiment.

## Consequences
- Good: clean architectural vs routing separation, measurable cache break-even under steady vs sparse traffic.
- Trade-off: 5-minute 1.25x cache-write charges can erode savings during sparse cold starts (explicitly swept in Doc 10).
