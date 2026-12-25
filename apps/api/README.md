# OpsPilot API

FastAPI modular monolith on Python 3.14. See the repository README for setup.

```
src/opspilot_api/
  core/        config, database + tenant sessions, telemetry
  auth/        OIDC login, server-side sessions, CSRF, RBAC permissions
  tenancy/     tenants, users, memberships
  inventory/   products, stock movements (the only code that changes stock)
  proposals/   AI-suggested changes awaiting human approval
  imports/     CSV upload -> object storage -> Celery -> Polars -> DuckDB profile
  ai/          LLMClient interface, Pydantic AI adapter, tool gateway, offline model
  audit/       append-only audit log
  worker.py    Celery app
migrations/    Alembic (includes row-level security policies and grants)
tests/         pytest against a real PostgreSQL database
```

Commands (from this folder):

| Task | Command |
| --- | --- |
| Install | `uv sync` |
| Migrate | `uv run alembic upgrade head` |
| Seed demo data | `uv run python -m opspilot_api.seed` |
| Run API | `uv run python -m opspilot_api.devserver` |
| Run worker | `uv run celery -A opspilot_api.worker worker -l info --pool=solo` (`--pool=solo` on Windows only) |
| Test | `uv run pytest` (needs the `opspilot_test` database) |
| Lint / types | `uv run ruff check src tests` · `uv run mypy src` |
