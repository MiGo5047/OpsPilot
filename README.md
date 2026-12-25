# OpsPilot

Operations copilot for small businesses: inventory, CSV imports, and an AI assistant
that can look things up and **propose** changes, but never makes them. A manager approves
every AI proposal, and everything is recorded in an append-only audit log.

The technology choices and their reasons are in the Technology Decision Record.

## Architecture

```
Browser ──► Next.js 16 (apps/web) ──/api proxy──► FastAPI (apps/api) ──► PostgreSQL 18 (RLS)
                                                     │        │
                                                     │        └──► Redis ◄── Celery worker
                                                     └──► LLM provider via LLMClient + tool gateway
```

- **One backend deployable** (modular monolith) and one web app. The API and worker share code.
- **Tenant isolation, twice:** every query runs in a tenant-scoped transaction, and PostgreSQL
  row-level security blocks other tenants' rows even for raw SQL. The app's DB role cannot bypass RLS.
- **AI guardrails:** only allow-listed tools exist (read tools plus one *propose* tool); no SQL
  from models; tenant comes from the session, never from model output; the person who asked
  cannot approve their own proposal; every tool call is audited.
- **Sessions:** OIDC authorization code + PKCE, tokens kept server-side, opaque httpOnly cookie, CSRF token on writes.

## Run it locally

### Option A: Docker (simplest)

```
docker compose up --build
```

Open http://localhost:3000 and pick a demo user.

### Option B: without Docker (how this machine is set up)

PostgreSQL 18 and Redis run inside WSL Ubuntu.

1. Start the database and Redis, and leave this window open:
   `powershell -File scripts/dev-services.ps1`
2. Backend, in `apps/api`:
   ```
   uv sync
   uv run alembic upgrade head
   uv run python -m opspilot_api.seed
   uv run python -m opspilot_api.devserver
   ```
3. Worker, in another terminal in `apps/api`:
   `uv run celery -A opspilot_api.worker worker -l info --pool=solo`
4. Frontend, in `apps/web`: `pnpm install` then `pnpm dev`
5. Open http://localhost:3000.

### Demo users (local only)

| User | Workspace | Role | Can |
| --- | --- | --- | --- |
| Asha Owner | Northwind Supplies | owner | everything |
| Ravi Manager | Northwind Supplies | manager | approve proposals, read audit log |
| Mei Operator | Northwind Supplies | operator | edit stock, import, use the assistant |
| Sam Viewer | Northwind Supplies | viewer | read only |
| Lena Acme | Acme Retail | owner | a separate tenant, to show isolation |

### Using a real LLM

The assistant defaults to `offline`, a built-in rule-based model, so it works without an API
key. To use Claude, set these in `apps/api/.env`:

```
OPSPILOT_LLM_MODEL=anthropic:claude-sonnet-5-5
ANTHROPIC_API_KEY=...
```

Any provider that Pydantic AI supports works the same way (for example `openai:...`).

### Single sign-on

Set `OPSPILOT_OIDC_ISSUER`, `OPSPILOT_OIDC_CLIENT_ID` and `OPSPILOT_OIDC_CLIENT_SECRET`, and
register `http://localhost:3000/api/auth/callback` as the redirect URI. Users are matched by
verified email to an invited account. Staging and production refuse dev login and require OIDC.

## Tests

| Suite | Command | Covers |
| --- | --- | --- |
| Backend | `cd apps/api && uv run pytest` | RLS, RBAC, CSRF, AI proposals, imports (26 tests) |
| End to end | `cd apps/web && pnpm exec playwright test` | login, dashboard, assistant to approval, CSV import |
| Static | `uv run ruff check` · `uv run mypy src` · `pnpm lint` · `pnpm exec tsc --noEmit` | lint and strict types |

## Not built yet

- Infrastructure as code and the production deployment target (waits on choosing a cloud).
- Workspace switching for users in more than one tenant, and member management.
- Langfuse wiring: OpenTelemetry spans are emitted, but no exporter is configured by default.
