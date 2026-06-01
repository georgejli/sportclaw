# Codebase Map

| Directory | Purpose |
|---|---|
| `backend` | FastAPI + Uvicorn backend — query engine, LLM routing, DB connection, caching |
| `backend/prompts` | Anthropic prompt templates for SQL generation and analysis |
| `backend/tools` | Tool handler schemas for structured LLM function calls |
| `frontend` | Next.js 16 frontend — chat UI, data visualization, research interface |
| `frontend/src/app` | Next.js App Router pages — research, feed, markets routes |
| `frontend/src/components` | React components — chat, data tables, Nivo charts, research blocks |
| `scripts` | Data loading and utility scripts |
| `tests` | Backend test suite |
| `.github` | GitHub config |
