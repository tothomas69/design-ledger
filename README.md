# DesignLedger

A structured workspace for capturing architecture feature requests — feature
designs, technical rationale, and the governance reviews each design triggers —
in one place, backed by a real database.

DesignLedger turns a long architecture-intake checklist into a guided,
section-by-section form. Each question carries its own purpose and worked
example, sections can be included or excluded per submission, and reusable
**profiles** preset which questions apply to a given kind of design. Submissions
are stored, tracked through a lifecycle (draft → review → submitted → approved),
and tagged with the formal review bodies they trigger (AIGB, Architecture Review
Board, Security Review, and so on).

---

## Stack

- **Python 3.13**
- **FastAPI** + **Jinja2** + **HTMX** — server-rendered UI, no JS build step
- **SQLAlchemy** + **Alembic** — ORM and migrations
- **PostgreSQL** (via Docker) for dev/prod; in-memory SQLite for tests
- **pytest** with an 80% coverage gate; **Ruff** for format and lint

---

## Prerequisites

- Python 3.13
- Docker (for the local Postgres container)
- A virtual environment tool (the project assumes a `.venv` in the repo root)

---

## Setup

From the repository root:

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate

# 2. Install the project and its dependencies
pip install -e .

# 3. Start the Postgres container
docker compose up -d

# 4. Configure the database connection
cp .env.example .env
#    then edit .env so DATABASE_URL points at the local Postgres container

# 5. Apply database migrations
alembic upgrade head
```

---

## Running the app

With the virtual environment active and Postgres running:

```bash
uvicorn src.web.main:app --reload
```

Then open **http://localhost:8000** — the root redirects to the intake page.

- **Intake** — create a feature request and fill it in, section by section.
- **Admin** — review, manage, and archive saved submissions.
- **Profiles** — configure which questions apply for a given kind of design.

`--reload` restarts the server automatically when you change Python files. For
template or CSS changes, a hard browser refresh (Cmd/Ctrl+Shift+R) may be needed
to bypass the cache.

---

## Running the tests

```bash
pytest tests/ -v
```

The suite covers the domain layer (schema, models, repository) and the web
routes (via FastAPI's `TestClient` against in-memory SQLite). Coverage must stay
at or above 80% or the run fails.

To format and lint:

```bash
ruff format src/ tests/
ruff check src/ tests/
```

---

## Database migrations

The schema is managed by Alembic. After changing an ORM model in
`src/core/models.py`:

```bash
# Generate a migration from the model changes
alembic revision --autogenerate -m "describe the change"

# Apply it
alembic upgrade head
```

Two project-specific notes:

- Add a trailing `# pragma: allowlist secret` to each new migration's
  `revision` line, so the pre-commit secret scan does not flag the
  high-entropy revision hash.
- Removing an enum value (e.g. a status) that already exists in the database
  requires a data migration to rewrite stranded rows first — otherwise those
  rows fail to load.

---

## Project layout

```
src/
  core/        Framework-agnostic domain: schema, models, db, repository.
               Never imports the web framework.
  web/         FastAPI app: routes, Jinja2 templates, static assets.
alembic/       Database migrations.
tests/         pytest suite, mirroring src/.
docs/          PRD and the as-built project guide.
```

The core layer is deliberately UI-agnostic: it knows nothing about FastAPI,
which is what allowed the UI to be rebuilt without touching the domain logic.
See `docs/as-built-project-guide.md` for the architecture in depth.

---

## License & ownership

© 2026 Tom Thomas. All rights reserved.
