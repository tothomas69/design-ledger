# As-Built Project Guide

> This document serves two purposes:
>
> 1. **Discovery** - find what exists before building something new
> 2. **Architecture** - document how systems are built and why
>
> Update this file with every commit. Keep it minimal and scannable.

---

## How to Maintain This Document

Before committing, ask: did I add, remove, or move any systems, components, or endpoints?
If yes - update the relevant section below before committing.

Include:

- Folder-level structure (not individual files)
- Major systems with their entry points and key functions
- API endpoints with input shape and purpose
- Architecture decisions and why they were made

Do NOT include:

- Individual file listings (LSP handles this)
- Implementation details (read the code)
- Generic framework conventions (project-specific only)

---

## Directory Structure

- `src/core/` — framework-agnostic domain package. Must not import any UI
  framework. Everything else depends on this; it depends on nothing in the UI.
- `src/web/` — FastAPI + Jinja2 + HTMX web layer. `main.py` is the ASGI app;
  `routes/` holds the route modules; `templates/` and `static/` carry the
  navy/teal design lifted from the original intake template (`static/img/`
  holds the brand logo).
- `alembic/` — database migrations. `env.py` reads DATABASE_URL from the
  environment and targets `models.Base.metadata`. Versions live in
  `alembic/versions/`.
- `tests/` — pytest suite, mirrors the modules under `src/`.
- `docs/` — PRD and this as-built guide.
- `docker-compose.yml` — local Postgres 16 for development. `.env.example`
  documents the connection variables; the real `.env` is gitignored.

## Systems

### Template schema (`src/core/schema.py`)

The single source of truth for the _structure_ of an architecture
feature-request. Defines the groups, the sections within them, each section's
requirement level, and the seed guidance content (purpose, example, rubric).

Key types and functions:

- `Group` — enum of the eight top-level groups (A-H). Values are the single
  letter used in section codes and as the stable DB key.
- `Requirement` — enum: REQUIRED, CONDITIONAL, OPTIONAL.
- `Section` — frozen pydantic model for one question. Validates that its code
  starts with its group's letter.
- `SECTIONS` — ordered tuple of all sections (35 total).
- `SECTIONS_BY_CODE` — O(1) lookup index.
- `get_section(code)` — fetch one definition, raises KeyError if unknown.
- `sections_in_group(group)` — sections for a group, in order.
- `required_section_codes()` — codes of REQUIRED sections, used to seed a new
  submission's included set.

Group H (Agentic AI) carries deliberately stricter rubrics: autonomy level,
tool/action surface, prompt-injection and input trust, human oversight, failure
containment, and evaluation. It is the group the future AI/Agentic profile
switches on.

### Database layer (`src/core/db.py`)

The only module that knows connection mechanics. Everything else takes a
Session and stays ignorant of how it was made.

- `get_database_url()` — reads DATABASE_URL from the environment; raises if
  unset (fails loudly rather than guessing a target).
- `build_engine(url)` — constructs an engine; adds the SQLite cross-thread
  argument when the URL is SQLite, so the same code serves Postgres (dev/prod)
  and in-memory SQLite (tests).
- `build_session_factory(engine)` — returns a sessionmaker.

### ORM models (`src/core/models.py`)

Three tables plus the declarative `Base` that Alembic targets.

- `Submission` — queryable metadata (feature_name, submitted_by, version,
  status, priority, governance_flags, profile_id FK, UTC created/updated).
  UUID primary key. `governance_flags` is a JSON array of GovernanceFlag values.
- `SectionAnswer` — one row per (submission, section_code), unique-constrained;
  carries `is_included` (bool) and `answer_text`. `section_code` is a plain
  string, validated in the app layer against the in-code schema — not a DB
  foreign key, because section definitions live in code.
- `Profile` — reusable preset; `included_section_codes` stored as a JSON array
  of code strings. Seeds a new submission's included sections.
- `SectionContentOverride` — runtime overrides of a section's guidance
  (purpose/example/rubric), keyed by `section_code`. Each field is nullable: a
  NULL field falls back to the code default in `schema.py`. Sparse — only edited
  sections have a row. Edits are global (one master value per section).
- `QAResult` — the most recent quality-assessment for a submission. One row per
  submission (submission_id unique); re-running QA replaces it. Stores the
  roll-up `overall_score`, `graded_section_count`, and the per-section audit as
  a JSON `sections` list (shape mirrors `qa.SectionAssessment`).
- Enums: `SubmissionStatus` (draft, in_review, submitted, approved, archived),
  `Priority` (critical, high, medium, low), and `GovernanceFlag` (aigb,
  architecture_review_board, security_review, legal_compliance,
  external_regulatory, none_required, other). Status and priority are stored as
  portable string values (`native_enum=False`); governance flags as JSON.

### Web layer (`src/web/`)

FastAPI app serving server-rendered Jinja2 templates with HTMX for inline
updates. Routes call `core.repository` and never touch the DB directly; the
`get_session` dependency (`deps.py`) yields a request-scoped session.

- `routes/intake.py` — create a submission; render the grouped editor; HTMX
  endpoints for save-answer, toggle-inclusion, status/priority/governance chips,
  and metadata save.
- `routes/admin.py` — list submissions, detail view, archive, **delete** (with
  browser-confirm guard in the template; removes submission + answers + QA
  result), and **Run QA** (`POST /admin/{id}/qa`): builds included+answered
  sections into QA inputs, grades them through the engine, stores the result,
  redirects to the detail view which renders the stored audit.
- `routes/profiles.py` — the **Settings** page (nav label 'Settings', route
  still `/profiles`): two chip-toggled panels, 'Create a profile'
  (list/create/edit profiles) and 'Edit purpose / example' (the global
  section-content editor, including rubric). Content routes live here too:
  `/content/{code}/edit` and `/content/{code}/reset`.

### Content resolution (`src/core/content.py`)

Section guidance (purpose/example/rubric) resolves as _override if present, else
the `schema.py` default_. `resolve_content` / `resolve_all` return the merged
view (including the resolved `rubric` tuple and `rubric_is_default`);
`set_override` writes an edit (empty string resets purpose/example, empty list
resets the rubric); `reset_section` removes all overrides. The intake form, the
content editor, and the QA engine all read through this resolver, so an edit is
reflected everywhere immediately.

### QA engine (`src/core/qa.py`)

Two-tier quality assessment, framework- and DB-agnostic (callers pass in
resolved content + answers and persist the result). Tier 1 `rules_findings` is a
cheap deterministic pass (empty/short/placeholder/thin checks) that also gates
Tier 2 via `_passes_rules_gate`. Tier 2 is the AI grade behind an abstract
`Grader`: `FakeGrader` (deterministic, for tests) and `ClaudeGrader` (Anthropic
API, model `claude-sonnet-4-6`, `max_tokens` 700, key read from
`ANTHROPIC_API_KEY`, `anthropic` imported lazily). `assess_submission` combines
both tiers across a submission, caps AI grading at `MAX_GRADED_SECTIONS_PER_RUN`
(cost guardrail), and rolls up the mean graded score. `_parse_grade_json`
defensively parses the model's JSON (strips fences, clamps score, degrades
gracefully).

The editor renders each group as a collapsible `<details>` block, with a sticky
bookmark bar that jumps to and expands a group. The Document Metadata block
(`templates/_meta_block.html`) carries feature name, submitted-by, date,
version, and three chip rows: status, priority, and governance flags. Group
titles in `schema.GROUP_TITLES` drive the group headers and admin view; the
bookmark bar uses its own shortened labels defined in `intake_editor.html`.

## API Endpoints

Server-rendered HTML routes (not a JSON API):

- `GET /intake` — create form + resume list.
- `POST /intake/create` — create a submission, redirect to its editor.
- `GET /intake/{id}` — the grouped editor.
- `POST /intake/{id}/answer/{code}` — save an answer (HTMX, returns a fragment).
- `POST /intake/{id}/include/{code}` — toggle inclusion (HTMX, re-renders editor).
- `POST /intake/{id}/status/{value}` · `/priority/{value}` · `/govflag/{value}`
  — chip toggles (HTMX, re-render the meta block).
- `POST /intake/{id}/metadata` — save submitted-by and version.
- `GET /admin` · `GET /admin/{id}` · `POST /admin/{id}/archive` ·
  `POST /admin/{id}/delete` — permanently removes the submission, its answers,
  and its QA result; redirects to the list. ·
  `POST /admin/{id}/qa` — run the two-tier QA and store the most recent result.
- `GET /profiles` (nav 'Settings'; optional `?tab=content`) · `POST /profiles/create` ·
  `GET|POST /profiles/{id}/edit`. Editing a profile changes only submissions
  created after the edit; existing submissions are independent.
- `GET|POST /content/{code}/edit` · `POST /content/{code}/reset` — edit or reset
  a section's purpose/example/rubric. Global: affects the guidance everywhere.

## Architecture Decisions

- **Layered, UI-agnostic core.** The domain lives in `src/core` and never
  imports the web framework. This preserves a swap-out seam so the front-end can
  change without touching domain logic, schema, or report rendering. The UI was
  initially built on Streamlit, then replaced with FastAPI + Jinja2 + HTMX to
  match the original intake template's design exactly; the core layer was
  untouched by that pivot, which is the payoff of the seam.
- **Template structure in code, content editable at runtime.** The set of
  sections and their grouping is a stable contract encoded in `schema.py` (fails
  at import if malformed). The guidance strings (purpose/example/rubric) defined
  there are seed defaults; an editable content store will override them later via
  a provider interface.
- **Frozen, self-validating schema models.** Sections are immutable pydantic
  models; duplicate codes and group/code mismatches raise at import rather than
  surfacing as subtle runtime bugs.
- **Three-state inclusion.** An answer is excluded, included-but-empty, or
  included-and-answered. Percent-complete is answered / included, not
  answered / total, so excluded questions do not count against a submission.
- **Section codes are not a DB foreign key.** Definitions are a versioned
  in-code contract, so `section_answers.section_code` is a validated string.
  This is a deliberate seam.
- **UUID primary keys.** Production-shaped: safe to merge across instances,
  does not leak row counts, fine to expose in URLs/reports.
- **One DATABASE_URL, one source of truth.** Both the app and Alembic read the
  connection string from the environment. `alembic.ini`'s `sqlalchemy.url` is
  intentionally blank; `env.py` resolves the URL via `get_database_url()` and
  loads `.env` for CLI convenience.
- **Tests use SQLite, migrations validated on Postgres.** Unit tests build an
  in-memory SQLite schema directly via `Base.metadata.create_all()` for speed
  and isolation, bypassing Alembic. The migrations themselves are validated
  against the real Postgres container, which is the coverage for that path.
- **Two-tier QA gates AI spend.** A cheap, deterministic rules pass runs first
  and gates the AI grade: blank, too-short, or placeholder answers are reported
  but never sent to the model. The AI grader sits behind an abstract `Grader`
  interface so the whole engine is testable with a `FakeGrader` (no key, no
  network); `ClaudeGrader` imports `anthropic` lazily and reads the key from the
  environment. A per-run section cap bounds worst-case spend.
- **QA stores only the most recent result.** One `qa_results` row per
  submission, replaced on re-run, rendered on the admin detail page without
  re-grading. History/audit-trail is deliberately out of scope for now.
- **Removing a persisted enum value needs a data migration.** Status and
  governance values are stored as strings. Deleting an enum member while a row
  still holds that value makes that row fail to load (`LookupError` on
  deserialize). Any enum-member removal must be paired with an `UPDATE` that
  rewrites stranded rows to a valid value.
- **Alembic revision hashes carry an allowlist pragma.** detect-secrets flags
  the high-entropy revision hash in each migration. Every migration's
  `revision` line gets a trailing `# pragma: allowlist secret` so the
  pre-commit secret scan does not block on it.

## Validation and Error Handling Standards

- Schema integrity is enforced at import time: section codes must be unique and
  must begin with their group's letter; every section must carry a non-empty
  purpose, example, and rubric.
- Helper lookups raise `KeyError` on unknown codes rather than returning None,
  so callers fail loudly instead of propagating a silent miss.
