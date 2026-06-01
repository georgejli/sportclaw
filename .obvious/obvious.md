# .obvious — Autobuild Context for georgejli/sportclaw

> Version: autobuild-setup-worker@1.1.0 · Installed: 2026-06-01

## Codebase Map

See `.obvious/codebase-map.md`.

## Repo Guidance

From `frontend/AGENTS.md`:
- This is **Next.js 16** — has breaking changes from previous versions. Always read `node_modules/next/dist/docs/` before writing any code. Heed deprecation notices.
- `frontend/CLAUDE.md` references `@AGENTS.md` — apply the same Next.js guidance.

From root `claude.md` (large LLM context doc — see repo file for full detail):
- The repo is an NFL analytics AI assistant. The backend generates SQL from natural language via Anthropic Claude and executes it against a PostgreSQL NFL stats database.
- The frontend is branded "Synthetica V4" — an AI-powered research interface.

**Key architectural constraints:**
- `ANTHROPIC_API_KEY` is required for the query engine to process AI queries (not needed to start the server — health endpoint works without it).
- `DATABASE_URL` must point to PostgreSQL. Default in `backend/db.py` is `localhost:5432`; docker-compose runs Postgres on external port `5433`.
- No auth layer — the app is publicly accessible.

## Local Verification

<!-- local-verification-summary:v1 -->
- **Typecheck command:** `cd frontend && npx tsc --noEmit` | verified
- **Lint command:** `cd frontend && npm run lint` | verified
- **Test command:** not_discovered (no test runner configured for backend; `tests/` directory exists)
- **Scoped typecheck:** `cd frontend && npx tsc --noEmit` | not_supported (tsc checks whole project)
- **Scoped lint:** `cd frontend && npx eslint <file>` | verified
- **Scoped test:** not_supported
- **Full-repo check safe:** yes
- **Scoped alternatives discovered:** no
<!-- /local-verification-summary -->

## Sandbox Snapshot

- **Snapshot ID:** `igufzqsg4arrwtit1pc8:default`
- **Captured:** 2026-06-01T22:00:00Z
- **State at capture:** PostgreSQL 17 running on port 5432, sportclaw DB with full schema (30 tables), Python deps installed, FastAPI backend running on port 8000, Next.js 16 dev server running on port 3000.
- **Restore skill:** `skills_operations({ operation: "load", skillName: "repo-local-dev" })`

## Bibliography

4 nodes upserted to Product Atlas (all created fresh):
- `sportclaw-backend` (system) — FastAPI backend entrypoint
- `sportclaw-frontend` (system) — Next.js 16 frontend
- `sportclaw-postgres` (infrastructure) — PostgreSQL 16 schema
- `sportclaw-anthropic` (integration) — Anthropic Claude query engine

## Security Scan

> **Status:** security_scan_queued — the scan runs asynchronously. Results will appear in Product Atlas when complete.
