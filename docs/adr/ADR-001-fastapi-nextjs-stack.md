# ADR-001: FastAPI and Next.js Stack

Status: Accepted (2026-12-20)

## Context
PayBoundary needs an async Python backend (for Pydantic AI, LangGraph, MCP SDK, and Decimal payroll math) with built-in request limits, concurrency caps, and OpenTelemetry support, plus a typed web console for three interactive views (simulator, HITL queue, trace replay/cost dashboard).

## Decision
Use Python 3.12+ with FastAPI 0.168.3 for the backend API and webhook intake (using `Depends(max_concurrency=...)`, body/form limits, and opt-in OpenTelemetry), and Next.js 16.5.2 (TypeScript, Tailwind CSS) for the operations console.

## Alternatives considered
- Django + DRF: heavier sync-first defaults; weaker fit for async streaming LLM/MCP calls.
- Streamlit for the UI: fast to prototype, poor fit for a 3-view operational approval console with optimistic-lock conflict UX, multi-tenant sessions, and embedded trace replay drawers.
- Separate Node.js backend: duplicates Python AI/statutory ecosystem across two runtimes.

## Consequences
- Good: strong typing end to end (Pydantic v2 + TypeScript), native async I/O, low deployment friction on Vercel + Fly.io/Railway.
- Trade-off: two build toolchains (Python and Node) maintained in one monorepo.
