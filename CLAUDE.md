# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Atamura SMS: a 3-stage payment-reminder SMS system for a property-management company (residents of a housing complex). There is **no payment data** — an operator uploads a fresh Excel list of debtors (phone + object) before each stage; the system validates it, sends via [Mobizon.kz](https://mobizon.kz), and tracks delivery. The three stages are: reminder → repeat → court-collection notice. UI and all user-facing strings are in Russian. Spec: `docs/tz-sms-v2.md`.

## Commands

Backend (`backend/`, Python 3.12, [uv](https://docs.astral.sh/uv/)):
```bash
# Postgres must be running — tests hit a live DB, there is no SQLite fallback:
docker run -d --name sms-test-pg -e POSTGRES_PASSWORD=test \
  -e POSTGRES_DB=atamura_sms_test -p 54329:5432 postgres:16-alpine

cd backend
uv sync
uv run pytest                              # full suite (unit + integration)
uv run pytest tests/unit/test_phones.py    # one file
uv run pytest -k reconcile                  # by name
uv run mypy                                 # strict; must pass
uv run ruff check .                         # lint
uv run coverage run -m pytest && uv run coverage report   # fail_under=80

# run the API locally (worker runs in-process):
DATABASE_URL=postgresql+asyncpg://postgres:test@127.0.0.1:54329/sms_dev uv run alembic upgrade head
uv run python -m app.cli create-admin --login admin --password '...' --name 'Админ'
uv run uvicorn app.main:app --port 8000
```

Frontend (`frontend/`, React 19 + Vite, Node 22):
```bash
cd frontend
npm install
npm test          # vitest run
npm run build     # tsc --noEmit && vite build
npm run dev       # dev server, proxies /api -> 127.0.0.1:8000
```

CI (`.github/workflows/ci.yml`) runs on a **self-hosted runner** (labels `self-hosted, sms`) and gates on ruff + mypy + pytest/coverage (backend) and vitest + build (frontend).

The Python package lives under `backend/src/` (`app.*`); config is in `backend/pyproject.toml`. Tests default to `postgresql+asyncpg://postgres:test@127.0.0.1:54329/atamura_sms_test` (override with `TEST_DATABASE_URL`).

## Architecture

The backend is layered — keep dependencies pointing inward:
- `api/routes/*` — thin FastAPI routers under `/api/v1` (system routes under `/api`). Auth is a session **cookie** (`sms_session`), not a bearer token. Role gate via `deps.py`: `Viewer` < `Operator` < `Admin` (`require_role`).
- `domain/*` — all business logic, **framework-free** (no FastAPI imports). This is where correctness lives.
- `infra/*` — SQLAlchemy 2 async models (`models.py`), the Mobizon HTTP client, Excel import/export, Argon2 security, and the `Clock` abstraction.
- `worker/loop.py` — the in-process dispatcher, started from `main.py`'s lifespan when `worker_enabled`.

### The worker is in-process, single-instance

`main.py` spawns `run_worker` as an asyncio task inside the API process (there is no separate worker service). Single-dispatcher safety comes from a **Postgres advisory lock** (`WORKER_LOCK_KEY` in `infra/db.py`) held for the worker's lifetime — a second app instance logs an error and does not dispatch. Each tick (`worker_tick`, default 30s) runs in order: `launch_due_stages` → `dispatch_once` → `reconcile_in_doubt_once` → `poll_statuses_once`.

### No-double-send guarantee (the core invariant)

This is the whole point of the design — do not weaken it without understanding all four mechanisms:
1. `messages` has `UNIQUE(stage_id, phone)` — physically one message per phone per stage.
2. `dispatch_once` commits `status='sending'` **before** the HTTP call. If the process dies between commit and the provider's response, on restart `mark_stuck_as_in_doubt` moves those rows `sending → in_doubt`, and `reconcile_in_doubt_once` calls the provider's `Message/List` (`find_recent_messages`) to check whether it actually went out — adopting it as `sent` if so, else re-queuing. No double send even across a crash.
3. Dispatch pulls its batch `WITH FOR UPDATE SKIP LOCKED`.
4. State machines in `domain/states.py` (`*_TRANSITIONS` tables + `can_transition`) are enforced; message lifecycle is `queued → sending → sent → delivered/undelivered/expired/status_unknown`, with `failed`/`in_doubt`/`status_unknown` being `REQUEUEABLE`.

### Sending safeguards (in `dispatch_once` / settings)

- **Dry-run**: on by default via settings; `SMS_FORCE_DRY_RUN` env forces it regardless. Dry-run and real messages carry `is_dry_run` and are reconciled/polled against the matching gateway (`Gateways.real` vs `Gateways.dry_run`).
- **Quiet hours**: sending only within the window (default 09:00–20:00 Almaty), checked by `domain/quiet_hours.py`.
- **Retries**: `RetryableSendError` backs off `1/2/4/8/16` min (`BACKOFF_MINUTES`), max 5 attempts → `failed`.
- **Auto-halt**: a `SystemSendError` (bad key/balance, or provider error code `30`) sets `settings.sending_halted` and stops all dispatch until an admin clears it — surfaced as a banner in the UI. Messages marked `sending` after the abort point are reverted to `queued`.
- Provider status strings are mapped in `FINAL_STATUS_MAP` (`domain/status_poll.py`); **unknown strings intentionally keep a message in `sent`** so a new provider status never silently finalizes anything. After 48h in `sent` a message becomes `status_unknown`.

### Stage flow

`create_campaign` seeds 3 pending stages. Operator uploads an Excel list → `parse_xlsx` validates → a `ListUpload` + `UploadRow`s are staged, returned as a validation report → operator confirms → `Recipient`s + `Message`s are created (`stage: list_uploaded`). Stage 2/3 exclude phones from the previous stage and the global stop-list. Stages can be scheduled (`launch_due_stages` fires them when due) or launched immediately (`sending`).

### Frontend

React 19 SPA (`react-router-dom` v7, no state library — plain `fetch` in `api/client.ts` + `api/resources.ts`). Auth context in `auth/`; route/action gating via `RequireAuth` / `RequireAction` against role capabilities in `auth/roles.ts`. Pages under `src/pages/*`. In prod, nginx serves the static build and proxies `/api`.

## Deployment

Prod is `sms.atamuragroup.kz` on a Yandex server (`94.131.95.63`), whole stack in Docker via `deploy/docker-compose.yml` (project `atamura-sms`): `db` (postgres:16), `api` (`backend/Dockerfile`, runs `alembic upgrade` then uvicorn, 1 worker), `web` (`deploy/web.Dockerfile`, SPA build → nginx). Deploy with `cd deploy && sudo docker compose up -d --build`. Requires `deploy/.env` and `deploy/api.env`. Legacy systemd/Caddy files (`deploy/atamura-sms.*`, `deploy/Caddyfile.sms`, `scripts/deploy.sh`) are for **decommissioned** servers — do not use.

## Conventions

- mypy is **strict** and ruff enforces `E,F,W,I,UP,B,SIM,RUF,ASYNC`. Cyrillic-in-string ruff rules (`RUF001/2/3`) are disabled on purpose — user-facing text is Russian.
- `DeprecationWarning`s from `app.*` are turned into errors in tests.
- All time goes through `Clock` (`SystemClock` in prod, `FrozenClock` in tests) — never call `datetime.now()` directly in domain/worker code.
- Domain errors (`NotFound`/`Conflict`/`Invalid` in `domain/errors.py`) are mapped to 404/409/422 by exception handlers in `main.py`; raise those instead of `HTTPException` from domain code.
