# ADR-012: Live Meta WhatsApp Cloud API Paired with a Next.js Web Simulator

Status: Accepted (2026-12-20)

## Context
South African frontline workers overwhelmingly communicate over WhatsApp (compressed photos, voice-to-text typos, colloquial phrasing). Relying solely on a web demo loses real webhook friction (HMAC signatures, media downloads, duplicate deliveries), while relying solely on live WhatsApp slows down testing and live technical demos.

## Decision
Support both channels feeding the same FastAPI intake pipeline:
1. Live Meta WhatsApp Cloud API webhook (verification challenge, `X-Hub-Signature-256` HMAC check, inbound text/image/PDF, outbound replies; free tier covers ~1,000 user-initiated service conversations/month).
2. Next.js Live Dispute Simulator mimicking WhatsApp uploads with tenant switching and three one-click scenario triggers ("BCEA Threshold Trap," "Prompt Injection PDF," "ERP Chaos Storm").

## Alternatives considered
- Simulator only: misses real webhook verification, signature checks, media download errors, and delivery retries.
- Twilio WhatsApp sandbox: extra vendor markup and sandbox join-code friction for reviewers.

## Consequences
- Good: real messaging integration plus deterministic, instant demos and CI/review ergonomics.
- Trade-off: Meta Business app setup and webhook tunneling/HTTPS deployment required for live WhatsApp tests.
