# Design Record: Editable Section Content (ContentProvider)

Status: **Built** · Last updated: 2026-06-26

This document is the master design record for making each section's **purpose**
and **example** (and later **rubric**) editable at runtime, without a code
change. The feature is built; the editor lives on the Profiles page as a second
tab ('Edit purpose / example'). Rubric editing remains deferred to the QA work.

---

## 1. Problem

Each of the 33 sections in the intake template carries three guidance fields —
`purpose`, `example`, and `rubric` — defined in `src/core/schema.py`. Today
those strings are hardcoded and frozen at import. To change the wording of, say,
**B2 Feasibility Assessment**'s purpose, you must edit Python and redeploy.

The PRD already commits to a "Content editor: edit each section's purpose,
example, and rubric without a code change." This record designs that feature.

---

## 2. Core model: master template record with override semantics

There is one **master template record** for section guidance. It has two
layers:

- **Defaults (code).** `schema.py` remains the seed source of truth. Every
  section ships with a default purpose/example/rubric. The app is fully
  functional with no database content present — this is a hard requirement
  carried over from the schema's existing design.
- **Overrides (database).** A new table stores edited guidance keyed by section
  code. An override, when present, supersedes the code default for that field.

**Resolution rule (the master record):** for any section field, the value the
app shows is _the override if one exists, else the code default_. This resolved
view — defaults with overrides layered on top — IS the master template record.
It is the single thing the intake form, the content editor, and the future QA
engine all read from.

```
                 ┌──────────────────────────┐
  schema.py  ──▶ │  resolve(code, field):   │ ──▶  intake form
  (defaults)     │   override if present,   │ ──▶  content editor
                 │   else default           │ ──▶  QA engine (rubric)
  DB override ──▶ └──────────────────────────┘
```

### Scope of an edit: GLOBAL

Editing a section's guidance changes it **everywhere** — it edits the master
template, not one submission. Rewriting B2's purpose changes B2's purpose on
every submission that displays it, present and future. This matches the mental
model of "a master record for the fields": you are curating the canonical
question set, not annotating an individual feature request.

> Note: this is deliberately different from how _answers_ and _profiles_ work.
> An answer is per-submission. A profile edit only affects future submissions.
> Guidance is global and immediate, because it is the template itself.

---

## 3. Data model

A single new table, `section_content_overrides`:

| column         | type       | notes                                          |
| -------------- | ---------- | ---------------------------------------------- |
| `section_code` | string, PK | e.g. "B2". One row per section, max 33 rows.   |
| `purpose`      | text, null | NULL = no override, fall back to code default. |
| `example`      | text, null | NULL = no override, fall back to code default. |
| `rubric`       | JSON, null | NULL = no override. (Deferred — see §7.)       |
| `updated_at`   | datetime   | UTC, for the record.                           |

Design choices:

- **Section code is the primary key, not a foreign key.** Consistent with the
  existing decision that section codes are validated in-app against the in-code
  schema, never a DB foreign key. A write validates the code via
  `schema.get_section(code)` before inserting.
- **Per-field nullability.** A row can override `purpose` while leaving
  `example` to fall back to default. You are not forced to copy the default
  into the override just to edit one field.
- **Sparse table.** Only edited sections get a row. An unedited section has no
  row and resolves entirely to code defaults. Reset-to-default is therefore
  "delete the row" (or null the field).

---

## 4. The resolution layer (ContentProvider)

A small module — call it `src/core/content.py` — owns the resolution rule. It is
the only place that knows overrides exist; everything else asks it for "the
content for B2" and gets back resolved values.

Proposed surface (names provisional):

```python
@dataclass(frozen=True)
class ResolvedContent:
    code: str
    purpose: str          # resolved: override or default
    example: str          # resolved: override or default
    purpose_is_default: bool   # True if showing the code default
    example_is_default: bool   # True if showing the code default

def resolve_content(session, code) -> ResolvedContent: ...
def resolve_all(session) -> dict[str, ResolvedContent]: ...
def set_override(session, code, *, purpose=None, example=None) -> None: ...
def reset_field(session, code, field) -> None: ...   # delete/null one field
def reset_section(session, code) -> None: ...        # delete the row
```

The `*_is_default` booleans let the content editor show "(default)" vs
"(edited)" state and enable/disable a per-field reset.

### Wiring into existing code

The intake route currently reads `section.purpose` / `section.example`
straight off the schema object. That changes to read from the resolver. Minimal,
surgical: the route's `_editor_context` builds each section dict from
`resolve_content(session, code)` instead of the raw schema fields. Nothing else
in the form changes.

---

## 5. The content editor (where you edit)

**DECISION NEEDED.** Two options, not yet chosen:

- **(A) Dedicated Content editor page** — a new top-nav item. Lists all 33
  sections grouped A–H; each shows current purpose/example with an edit form
  and a per-field "reset to default". Best for deliberate curation: you see the
  whole template and edit methodically. Recommended.
- **(B) Inline edit on the intake form** — a small pencil next to each
  purpose/example that opens it for editing in place. Convenient for spot-fixes
  while filling a form, but mixes "answer this submission" with "edit the
  template," which are different mental modes.

Recommendation: **(A) dedicated page.** It keeps template-editing separate from
submission-filling, mirrors how Profiles already works (a config surface of its
own), and is the natural home for reset-to-default. Inline could be added later
if desired.

### Reset to default: YES

Because `schema.py` always holds the original, every edited field can be reset
to its code default. The editor shows whether each field is currently default
or edited, and offers reset on edited fields. This is the safety net that makes
editing low-risk: nothing is ever permanently lost.

---

## 6. Routes (if dedicated page)

Server-rendered, consistent with the rest of the app:

- `GET /content` — list all sections grouped A–H, each with resolved
  purpose/example and default/edited state.
- `GET /content/{code}/edit` — edit form for one section, pre-filled.
- `POST /content/{code}/edit` — save overrides for purpose and/or example.
- `POST /content/{code}/reset` — reset the whole section to defaults.
- `POST /content/{code}/reset/{field}` — reset one field to default.

---

## 7. What is in and out of scope for the first build

**In scope:**

- The `section_content_overrides` table + Alembic migration.
- `content.py` resolver with override/default/reset logic.
- Intake form reads guidance through the resolver.
- A dedicated Content editor page (pending the §5 decision).
- Reset-to-default per field and per section.
- Tests: resolver logic, repository writes, route flow.

**Deferred:**

- **Rubric editing.** The rubric is a tuple of checklist strings used by the
  (not-yet-built) QA engine, not shown on the form. Editing it is best designed
  _with_ the QA engine, so the column is provisioned now but rubric editing in
  the UI is deferred to the QA work.
- **Markdown rendering** of purpose/example. Today they are plain text. If rich
  formatting is wanted, that is a later enhancement.
- **Edit history / audit trail.** `updated_at` is recorded, but full change
  history (who changed what, when, prior value) is out of scope for now.

---

## 8. Open decisions to confirm before building

1. **Edit location:** dedicated Content editor page (recommended) vs inline on
   the intake form. (§5)
2. **Rubric:** confirm rubric editing is deferred to the QA-engine work, with
   the column provisioned now. (§7)
3. **Naming:** `section_content_overrides` table, `content.py` module,
   `/content` route — confirm or rename.

---

## 9. Build order (once decisions are locked)

1. Model + migration for `section_content_overrides` (with the allowlist
   pragma on the revision line).
2. `content.py` resolver + repository writes, with tests.
3. Wire the intake form to read through the resolver (no visible change yet).
4. Build the Content editor page + routes + reset.
5. Update `as-built-project-guide.md` and this record's status to "Built."
