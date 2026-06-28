# Product Requirements Document - DesignLedger

## What We Are Building

DesignLedger is a structured workspace for capturing feature designs,
architectural decisions, and technical rationale in one place. It turns a
static architecture feature-request template into a configurable intake
application: answers are stored in a database, the set of questions is
configurable per design, captured answers are quality-checked, and a styled
report can be viewed and exported.

## Problem We Are Solving

- Architecture feature requests are captured in ad-hoc documents that are
  inconsistent, hard to query, and easy to leave half-finished.
- "Complete" is judged by whether a field has any text, not by whether the
  answer actually contains the detail a reviewer needs.
- Not every design needs every question, but trimming the template by hand for
  each submission is tedious and error-prone.
- The people experiencing this are architects and senior engineers submitting
  features for product consideration, and the reviewers who must assess them.
- Success looks like: a consistent, queryable record of design decisions where
  gaps in reasoning are surfaced before a request reaches review.

## Implementation status (as of Stage 6)

Built: guided intake with grouped sections, metadata, governance flags,
profiles (create + edit), editable section content (purpose/example/rubric) on
the Settings page, and the two-tier QA engine (rules pass + Claude-Sonnet grade)
run from the admin detail page with the most-recent result stored and displayed.

Not yet built: the styled report render + PDF export path.

## Goals

- Capture architecture feature requests through a guided, grouped form backed
  by a database.
- Let each design include or exclude individual questions, seeded from a
  reusable profile.
- Assess the quality of each captured answer, not just its presence, using a
  cheap rules pass followed by an AI grade against a per-section rubric.
- Produce a styled report viewable in-app and exportable to PDF.
- Keep the domain logic framework-agnostic so the UI can change without a
  rewrite.

## Features

- Intake page: grouped expanders (one per template group) with a percent-
  complete indicator, inline purpose and example guidance, and per-question
  include/exclude.
- Admin page: review, manage, and edit submissions stored in the database;
  export reports.
- Profile configuration page: define reusable presets of included questions
  for a given architecture type (e.g. API feature, internal tool, AI/agentic
  feature).
- Content editor: edit each section's purpose, example, and rubric without a
  code change.
- Two-tier QA: rules-based checks (length, placeholder detection, required-
  keyword presence) gate an on-demand AI grade. Per-question audit and a
  whole-submission roll-up.
- Report rendering: a single HTML render path reused for both the in-app view
  and the PDF export.

## Technical Requirements

- Python 3.13, tab indentation, Ruff, pytest with 80% coverage, detect-secrets,
  per project standards.
- Layered architecture: a framework-agnostic `core` package; the UI depends on
  core, never the reverse.
- PostgreSQL via SQLAlchemy, schema managed with Alembic migrations.
- Streamlit UI (multi-page), with the swap-out seam preserved for a future
  FastAPI front-end.
- Claude API behind a provider interface for the QA grade (default Sonnet),
  mockable in tests and swappable by model.
- Report rendering via Jinja2 templates reusing the existing intake CSS; PDF
  export via a headless-browser render path.

## Out of Scope

- Authentication and multi-tenant user management (single-operator homelab use
  initially).
- Real-time collaborative editing of a submission.
- Integrations with external trackers (Jira, etc.) — possible future work.

## Definition of Done

- All acceptance criteria met
- All tests pass with minimum 80% coverage
- No linter, formatter, or type checker issues
- docs/as-built-project-guide.md updated to reflect changes
