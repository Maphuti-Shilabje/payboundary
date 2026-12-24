# Hosted Deployment Blueprint (≤ $30 USD Eval Budget)

Target architecture matching [docs/13-deployment-operations.md](../docs/13-deployment-operations.md):

| Component | Target Host | Tier / Notes |
|---|---|---|
| `web/` (Next.js 16.5) | Vercel | Hobby tier (`web/` root dir, `web/vercel.json`) |
| `api` (FastAPI) | Fly.io (`deploy/fly.api.toml`) or Railway | `jnb` (Johannesburg) region, `512mb`, `min_machines_running = 0` |
| `mcp_server`, `chaos_proxy`, `mock_erp`, `metering_proxy` | Fly.io / Railway private network | Internal service URLs (disable chaos endpoints outside demo) |
| Postgres 17 + `pgvector` | Neon or Supabase | Free tier with `CREATE EXTENSION vector;` enabled |
| WhatsApp Cloud API | Meta Developer App | Free tier (~1,000 service conversations/mo) → `/webhooks/whatsapp` |
| Langfuse + ClickHouse | Local Docker Compose (`--profile observability`) | Kept local to avoid extra hosted RAM cost |

## Step-by-step rollout

1. **Database (Neon / Supabase Postgres 17 + pgvector):**
   ```bash
   export DATABASE_URL="postgresql://<user>:<pass>@<host>/<db>?sslmode=require"
   uv run python -m migrations.runner migrate
   uv run python -m migrations.runner seed
   uv run python -m backend.retrieval.ingest
   ```

2. **Backend API (Fly.io):**
   ```bash
   fly secrets set \
     DATABASE_URL="$DATABASE_URL" \
     HITL_ED25519_PRIVATE_KEY="..." \
     HITL_ED25519_PUBLIC_KEY="..." \
     PII_VAULT_ENCRYPTION_KEY="..." \
     MCP_CALLER_TOKEN_SECRET="..." \
     MANAGER_AUTH_SECRET="..." \
     WHATSAPP_APP_SECRET="..." \
     WHATSAPP_VERIFY_TOKEN="..." \
     CORS_ORIGINS="https://<your-vercel-app>.vercel.app" \
     CHAOS_ENDPOINTS_ENABLED="false"
   fly deploy -c deploy/fly.api.toml
   ```

3. **Frontend (`web/` on Vercel Hobby):**
   - Set Root Directory to `web`.
   - Set `NEXT_PUBLIC_API_URL=https://payboundary-api.fly.dev`.
   - Deploy from `main`.
   - Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) are applied via `web/vercel.json`.

4. **Meta WhatsApp Webhook:**
   - Callback URL: `https://payboundary-api.fly.dev/webhooks/whatsapp`
   - Verify token: exact match of `WHATSAPP_VERIFY_TOKEN`.
   - Subscribe to `messages` field; verify HMAC `X-Hub-Signature-256` delivery.
