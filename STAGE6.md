# Stage 6 — QA Engine: how to finish

Everything for Stage 6 is **written and staged but NOT committed**, per your
instruction. The code is complete; what remains are commands only you can run on
your Mac (install a package, apply the migration, run the tests, then commit).

## What was built

- **QA engine** (`src/core/qa.py`): two-tier assessment. Tier 1 is a cheap
  deterministic rules pass (empty/short/placeholder/thin checks) that gates
  Tier 2, the AI grade. The grader sits behind an abstract `Grader`:
  `FakeGrader` (tests) and `ClaudeGrader` (Claude Sonnet, `max_tokens` 700,
  reads `ANTHROPIC_API_KEY` from the environment, `anthropic` imported lazily).
  Per-run section cap as a cost guardrail. Mean-of-graded roll-up.
- **`QAResult` model + `qa_results` migration**: one row per submission (the
  most recent result), replaced on re-run.
- **Admin detail "Run QA" button** (`POST /admin/{id}/qa`): grades the
  included+answered sections through the engine, stores the result, and shows a
  per-section audit + roll-up score that persists across visits.
- **Editable rubric**: the content editor (Settings → "Edit purpose / example")
  now edits the rubric too, one point per line, with reset-to-default.
- **UI**: Settings page tabs are now **chips**; the header nav item
  "Profiles" is renamed **"Settings"** (route is still `/profiles`).

## Commands to run (in order)

From the project root, with the venv active:

```bash
# 1. Install the Anthropic SDK (now in pyproject dependencies)
pip install anthropic

# 2. Apply the qa_results migration.
#    A migration file is already written:
#      alembic/versions/a1b2c3d4e5f6_add_qa_results.py
#    Its revision id is hand-written. If you'd rather Alembic generate it,
#    delete that file first, then run:
#      alembic revision --autogenerate -m "add qa_results"
#    and add  # pragma: allowlist secret  to the new revision line.
#    Otherwise, just apply the one provided:
alembic upgrade head

# 3. Run the tests and the linter/formatter
pytest tests/ -v
ruff format src/ tests/
ruff check src/ tests/
```

## Then review and commit

Stage 6 was left uncommitted on purpose so you can review the diff. When you're
happy:

```bash
git add -A
git commit -m "feat: stage 6 — two-tier QA engine, rubric editing, Settings page"
```

The migration's revision lines already carry `# pragma: allowlist secret`, so
the pre-commit secret hook should pass clean.

## To actually run a live grade

The `ClaudeGrader` reads `ANTHROPIC_API_KEY` from the environment. Make sure
it's set in your shell (or `.env`) before clicking **Run QA** on a submission's
admin detail page. Without a key, the rules pass still runs, but the AI grade
will raise — that's by design (no silent no-op).

## Heads-up / things to verify

- **`anthropic` must be installed** before "Run QA" works; the import is lazy,
  so tests pass without it, but a live grade needs it.
- **Token budget**: `max_tokens` is 700 per section grade, per-section calls,
  capped at 33 sections/run. A full grade is a few cents at Sonnet pricing.
- If `pytest` surfaces anything, it'll be in the new `tests/test_qa.py` or the
  QA additions to `tests/test_web_routes.py`. The QA route test monkeypatches
  `ClaudeGrader` to `FakeGrader`, so no key or network is needed for tests.
