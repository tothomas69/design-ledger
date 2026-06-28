"""Resolution of section guidance content: code defaults plus DB overrides.

Each section's purpose/example/rubric has a default defined in schema.py. This
module layers optional database overrides on top: when an override exists for a
field, it supersedes the default; otherwise the default shows through. The
resolved view — defaults with overrides applied — is the single source the
intake form, the content editor, and (later) the QA engine all read from.

Edits are global. An override changes the canonical guidance for a section
everywhere it appears, not for one submission.

Section codes are validated against the in-code schema before any write, so an
override cannot reference a section that does not exist.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core import schema
from src.core.models import SectionContentOverride


@dataclass(frozen=True)
class ResolvedContent:
	"""A section's guidance after applying any overrides.

	Attributes:
		code:               The section code.
		purpose:            Resolved purpose (override if set, else default).
		example:            Resolved example (override if set, else default).
		rubric:             Resolved rubric tuple (override if set, else default).
		purpose_is_default: True when purpose is the code default (not overridden).
		example_is_default: True when example is the code default (not overridden).
		rubric_is_default:  True when rubric is the code default (not overridden).
	"""

	code: str
	purpose: str
	example: str
	rubric: tuple[str, ...]
	purpose_is_default: bool
	example_is_default: bool
	rubric_is_default: bool


def _override_for(session: Session, code: str) -> SectionContentOverride | None:
	"""Return the override row for a section code, or None if unedited."""
	return session.get(SectionContentOverride, code)


def resolve_content(session: Session, code: str) -> ResolvedContent:
	"""Resolve one section's guidance, applying any override over the default.

	Args:
		session: The active session.
		code:    A valid section code.

	Returns:
		The resolved content, flagging which fields are still defaults.

	Raises:
		KeyError: If the code is not a known section.
	"""
	section = schema.get_section(code)
	override = _override_for(session, code)
	return _resolve_one(section, override)


def _resolve_one(section, override: SectionContentOverride | None) -> ResolvedContent:
	"""Resolve a single section against an optional override row."""
	purpose_override = override.purpose if override else None
	example_override = override.example if override else None
	rubric_override = override.rubric if override else None

	return ResolvedContent(
		code=section.code,
		purpose=purpose_override if purpose_override is not None else section.purpose,
		example=example_override if example_override is not None else section.example,
		rubric=(tuple(rubric_override) if rubric_override is not None else section.rubric),
		purpose_is_default=purpose_override is None,
		example_is_default=example_override is None,
		rubric_is_default=rubric_override is None,
	)


def resolve_all(session: Session) -> dict[str, ResolvedContent]:
	"""Resolve guidance for every section in the template.

	Loads all overrides in one query, then resolves each section against them,
	so this is a single database round-trip rather than one per section.

	Args:
		session: The active session.

	Returns:
		A mapping of section code to its resolved content.
	"""
	overrides = {row.section_code: row for row in session.scalars(select(SectionContentOverride))}

	resolved: dict[str, ResolvedContent] = {}
	for section in schema.SECTIONS:
		resolved[section.code] = _resolve_one(section, overrides.get(section.code))
	return resolved


def _get_or_create_override(session: Session, code: str) -> SectionContentOverride:
	"""Return the existing override row for a code, creating an empty one if needed."""
	override = _override_for(session, code)
	if override is None:
		override = SectionContentOverride(section_code=code)
		session.add(override)
	return override


def set_override(
	session: Session,
	code: str,
	*,
	purpose: str | None = None,
	example: str | None = None,
	rubric: list[str] | None = None,
) -> SectionContentOverride:
	"""Set purpose, example, and/or rubric overrides for a section.

	For purpose and example, an empty string resets that field to default (the
	column is set back to NULL). For rubric, an empty list resets it to default.
	Passing None for a field leaves that field's current override unchanged.

	Args:
		session: The active session. The caller commits.
		code:    A valid section code.
		purpose: New purpose, "" to reset, or None to leave as-is.
		example: New example, "" to reset, or None to leave as-is.
		rubric:  New rubric points, [] to reset, or None to leave as-is.

	Returns:
		The override row (or the deleted row object when fully reset).

	Raises:
		KeyError: If the code is not a known section.
	"""
	schema.get_section(code)
	override = _get_or_create_override(session, code)

	if purpose is not None:
		override.purpose = purpose.strip() or None
	if example is not None:
		override.example = example.strip() or None
	if rubric is not None:
		cleaned = [line.strip() for line in rubric if line.strip()]
		override.rubric = cleaned or None

	# If every field ended up back at default, drop the row entirely so an
	# unedited section leaves no trace.
	if override.purpose is None and override.example is None and override.rubric is None:
		session.delete(override)
		session.flush()
		return override

	session.flush()
	return override


def reset_section(session: Session, code: str) -> None:
	"""Remove all overrides for a section, reverting it fully to defaults.

	Args:
		session: The active session. The caller commits.
		code:    A valid section code.

	Raises:
		KeyError: If the code is not a known section.
	"""
	schema.get_section(code)
	override = _override_for(session, code)
	if override is not None:
		session.delete(override)
		session.flush()
