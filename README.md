# TaleemOS

Multi-tenant school management SaaS platform (T01 — Repository and Local Services).

## Tech Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, TanStack Query
- **Backend:** Python, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic
- **Database:** PostgreSQL 16 (Docker Compose)

## Repository Structure

```text
apps/
  api/                  FastAPI modular monolith, SQLAlchemy 2.0, Alembic, pytest
  web/                  React + TypeScript + Vite + Tailwind CSS + TanStack Query
infra/                  Infrastructure notes and local service helpers
docs/                   Architecture decisions and runbooks
taleemos-plan/          Planning kit, specification, tasks, and handoff templates
docker-compose.yml      Local PostgreSQL service
.env.example            Safe environment variable template
```

## Prerequisites

- Python 3.12+
- Node.js 20+ and npm
- Docker Desktop / Docker Compose

## Quick Start

1. **Create local environment file:**
   ```bash
   cp .env.example .env
   ```
   Ensure `APP_SECRET_KEY` and `DATABASE_URL` are set in `.env`. Missing required secrets will cause the API to fail safely at startup.

2. **Start PostgreSQL:**
   ```bash
   docker compose up -d postgres
   ```

3. **Database migrations & seed (`apps/api`):**
   ```bash
   cd apps/api
   alembic upgrade head
   python scripts/seed_dev.py
   ```

4. **Backend setup & start (`apps/api`):**
   ```bash
   cd apps/api
   python -m venv .venv
   # Windows PowerShell: .venv\Scripts\Activate.ps1
   # Linux/macOS: source .venv/bin/activate
   pip install -r requirements.lock
   python run.py
   # Or with auto-reload: uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

5. **Outbox Worker (`apps/api`, background process):**
   ```bash
   cd apps/api
   python -m app.workers.runner          # continuous polling loop
   python -m app.workers.runner --once   # single-batch pass
   ```

6. **Frontend setup & start (`apps/web`):**
   ```bash
   cd apps/web
   npm ci
   npm run dev
   ```
   Open `http://localhost:5173` to view the TaleemOS Health Screen.

## Verification, Contract Checks & Tests

- **OpenAPI snapshot & drift check (`apps/api`):**
  ```bash
  cd apps/api
  python scripts/export_openapi.py          # regenerate apps/api/openapi.json
  python scripts/export_openapi.py --check  # fail if FastAPI schema drifted
  ```

- **TypeScript client generation & drift check (`apps/web`):**
  ```bash
  cd apps/web
  npm run client:generate   # regenerate src/generated/schema.ts and client.ts
  npm run client:check      # fail if generated client differs from openapi.json
  ```

- **Backend compilation & existing tests (`apps/api`):**
  ```bash
  cd apps/api
  python -m compileall app
  pytest
  ```

- **Frontend tests & production build (`apps/web`):**
  ```bash
  cd apps/web
  npm test
  npm run build
  ```

- **CI workflow:** Defined in `.github/workflows/ci.yml` (runs Python compileall, OpenAPI drift check, generated client drift check, existing tests, and `tsc -b && vite build`).
- **Database failure & recovery check:**
  1. Stop PostgreSQL: `docker compose stop postgres`
  2. Refresh `http://localhost:5173` — the UI reports `Database Unavailable` (HTTP 503 from `/api/v1/health/ready`).
  3. Start PostgreSQL: `docker compose start postgres`
  4. Click **Retry Check** — the UI recovers to `Ready` (HTTP 200).
