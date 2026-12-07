# how-i-spend

A responsive personal expense tracker, with AI insights and voice input/output planned.

> Status: foundation phase. See [docs/adr](docs/adr) for decisions and
> [CONTRIBUTING.md](CONTRIBUTING.md) for the working agreement.

## Structure
```
backend/    FastAPI service (Python)
frontend/   React + TypeScript app (Vite)
docs/adr/   Architecture decision records
```

## Quick start
Prerequisites: Node 22+, Python 3.13+, [uv](https://docs.astral.sh/uv/), Docker.

```bash
docker compose up -d db                      # Postgres on :5432

cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head              # create/upgrade tables
uv run python -m app.db.seed             # optional: sample data (safe to re-run)
uv run uvicorn app.main:app --reload         # API on :8000 (docs at /docs)

cd ../frontend
npm install
npm run dev                                  # App on :5173, proxies /api to :8000
```

Checks: backend `uv run ruff check . && uv run mypy && uv run pytest`;
backend tests need the Postgres container running;
after changing a model: `uv run alembic revision --autogenerate -m "<what changed>"`;
frontend `npm run lint && npm run typecheck && npm test`.

## Your data
Postgres data lives in the `pgdata` Docker volume, so it survives restarts, `docker compose stop`
and `docker compose down`.

**Warning:** `docker compose down -v`, `docker volume rm` and Docker Desktop's "Clean / Purge data"
delete the volume and all your data. Back up first:

```bash
scripts/db-backup.sh                          # writes backups/howispend-<timestamp>.sql (git-ignored)
scripts/db-restore.sh backups/<file>.sql      # replaces ALL current data after a y/N prompt
```

## Deploy (always-on, any device)
One Docker image serves the API and the built frontend, behind a single-user password (HTTP Basic).
1. **Database:** create a free [Neon](https://neon.tech) Postgres project; copy its connection string.
2. **App:** push this repo to GitHub, then on [Render](https://render.com) choose *New > Blueprint*
   and select the repo (uses `render.yaml`). Set `DATABASE_URL` (Neon string) and `APP_PASSWORD`.
3. Open the `onrender.com` URL on any device, log in (any username + your password).
   On first start it runs migrations and creates your account with starter categories.

**AI quick add (optional):** create a free key at [Google AI Studio](https://aistudio.google.com/apikey)
and set `GEMINI_API_KEY` in Render. Without it, `/expenses/parse` answers 503 and the rest works.
`GEMINI_MODEL` (default `gemini-2.5-flash`) switches the model if Google retires it.

Free Render services sleep after ~15 min idle (first request takes ~30s). Back up Neon data with
`pg_dump "<neon url>" > backup.sql` now and then.

## Releasing
Render's **Auto-Deploy is Off**: merging to `main` does not deploy. To ship a batch of merged PRs as one deployment:
1. Render dashboard > how-i-spend > **Manual Deploy > Deploy latest commit**.
2. Watch **Events** until Live, then check https://how-i-spend.onrender.com/api/v1/health.
3. Roll back by redeploying an earlier successful deploy from **Events**.

If the batch includes a database migration, take a Neon backup first (`pg_dump "<neon url>" > backup.sql`).
Commits on `main` newer than the live deploy's commit (shown in Events) are not yet deployed.
