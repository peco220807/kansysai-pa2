# Backend: first end-to-end slice

Text command → drafts → questions → confirmation → tasks on the board. Owner: Symbat Saparbay.

## Run

```bash
cd backend
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
docker compose up -d                              # PostgreSQL 16
export DATABASE_URL=postgresql+psycopg://kanban:kanban@localhost:5432/kanban
uvicorn app.main:app --reload                     # API page: http://localhost:8000/docs
```

On Windows PowerShell use `$env:DATABASE_URL="..."` instead of `export`.
Without `DATABASE_URL` the API uses a local SQLite file, which is enough for a quick look.
Set `JWT_SECRET` to your own value outside development.

## Test

The tests delete and create all tables, so they need a separate database.

```bash
docker compose exec db createdb -U kanban kanban_test
export TEST_DATABASE_URL=postgresql+psycopg://kanban:kanban@localhost:5432/kanban_test
pytest -q
```

Without `TEST_DATABASE_URL` the tests use SQLite and skip the parallel confirmation test, because SQLite has no row locks.

## Structure

| Path | Content |
|---|---|
| `app/api/routes.py` | HTTP endpoints (BE-06 paths) |
| `app/services/access.py` | Permission rules, used by every service |
| `app/services/tasks.py` | The only module that writes tasks |
| `app/services/ai_commands.py` | Life cycle of a command, confirmation |
| `app/ai/parser.py` | `CommandParser` interface and a temporary rule-based parser |
| `app/ai/resolvers.py` | Names and dates → IDs and deadlines, never a guess |

## Not implemented yet

Voice upload, transcript correction, LLM parser, AI worker, Redis, MinIO, WebSocket, edit and delete of tasks,
refresh token, Alembic migrations.
