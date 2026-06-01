---
name: local-dev
description: Bring up the sportclaw NFL analytics stack locally - PostgreSQL, FastAPI backend, and Next.js frontend.
version: 1.0.0
triggers:
  - local dev
  - start dev
  - run locally
  - postgres setup
  - backend start
  - frontend start
  - dev environment
author: autobuild-setup-worker
created: 2026-06-01
---

# Local Dev - sportclaw

Installed: 2026-06-01 | Snapshot: igufzqsg4arrwtit1pc8:default

## Prerequisites

| Runtime | Version | Notes |
|---|---|---|
| Python | 3.13.x | Used for FastAPI backend |
| Node.js | 20.x | Used for Next.js frontend |
| npm | 10.x | Frontend package manager |
| PostgreSQL | 17+ | Database - apt or docker |

No Docker required for the app itself. docker-compose.yml provides Postgres only
(external port 5433 -> internal 5432).

## Environment Setup

The backend reads DATABASE_URL from the environment.
Default in backend/db.py: postgresql://sportclaw:sportclaw@localhost:5432/sportclaw

If using Docker Compose Postgres (external port 5433):
  DATABASE_URL=postgresql://sportclaw:sportclaw@localhost:5433/sportclaw

If using local PostgreSQL install (port 5432, as used in autobuild sandbox):
  DATABASE_URL=postgresql://sportclaw:sportclaw@localhost:5432/sportclaw

Anthropic API key (required for AI queries - NOT needed to start the server):
  ANTHROPIC_API_KEY=sk-ant-...

Without ANTHROPIC_API_KEY the /health endpoint works but /api/query fails.

## Install Commands

Backend (from repo root):
  pip install -r requirements.txt

Frontend:
  cd frontend && npm ci

## Database Setup

### Option A - Docker Compose (matches repo design)

  docker compose up -d

Schema from schema.sql is loaded automatically on first container start.

### Option B - Local PostgreSQL (used during autobuild install)

  sudo apt-get install -y postgresql postgresql-client
  sudo pg_ctlcluster 17 main start
  sudo -u postgres psql -c "CREATE USER sportclaw WITH PASSWORD 'sportclaw';"
  sudo -u postgres psql -c "CREATE DATABASE sportclaw OWNER sportclaw;"
  sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE sportclaw TO sportclaw;"
  sudo -u postgres psql -d sportclaw -c "GRANT ALL ON SCHEMA public TO sportclaw;"
  sudo -u postgres psql -d sportclaw -f schema.sql

30 tables are created: players, teams, games, plays, rosters, contracts,
injuries, advanced_passing_stats, advanced_receiving_stats, advanced_rushing_stats,
nextgen_stats, snap_counts, and query_cache.

## Start Commands

Backend (from repo root):
  export DATABASE_URL=postgresql://sportclaw:sportclaw@localhost:5432/sportclaw
  export ANTHROPIC_API_KEY=sk-ant-...
  python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

Starts in ~2s. Port: 8000.

Frontend:
  cd frontend && npm run dev

Starts in ~400ms. Port: 3000 (redirects to /research).

## Primary Flow (verified 2026-06-01)

1. Open http://localhost:3000 -- redirects to /research (Synthetica V4 UI)
2. Research page shows chat textarea with sample NFL questions
3. Submit a query (requires ANTHROPIC_API_KEY for AI processing)
4. Backend returns structured JSON: SQL, analysis, chart descriptors
5. Frontend renders data tables and Nivo visualizations

Evidence from autobuild install:
- GET /health returned {"status":"ok"} -- verified
- GET http://localhost:3000/ returned Next.js HTML titled "Synthetica V4" -- verified
- psql shows 30 tables -- verified
- cd frontend && npx tsc --noEmit -- clean, verified
- cd frontend && npm run lint -- clean, verified

## Known Blockers

| Blocker | Severity | Workaround |
|---|---|---|
| ANTHROPIC_API_KEY missing | Non-blocking for start | /health ok; /api/query fails without it |
| Docker unavailable in sandbox | Non-blocking | Use local PostgreSQL (Option B) |
| db.py defaults port 5432 but docker-compose uses 5433 | Non-blocking | Set DATABASE_URL explicitly |

## Verification Commands

Backend health:
  curl http://localhost:8000/health
  Expected: {"status":"ok"}

Frontend:
  curl -I http://localhost:3000/
  Expected: 307 or 200

Database:
  psql postgresql://sportclaw:sportclaw@localhost:5432/sportclaw -c "\dt"
  Expected: 30 rows

Typecheck:
  cd frontend && npx tsc --noEmit
  Expected: no output (clean)

Lint:
  cd frontend && npm run lint
  Expected: no errors
