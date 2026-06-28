"""Tests for the section-content resolver (defaults plus overrides)."""

import pytest

from src.core import content, schema


def test_resolve_returns_default_when_no_override(db_session):
	"""With no override, resolved content equals the schema default."""
	section = schema.SECTIONS[0]
	resolved = content.resolve_content(db_session, section.code)

	assert resolved.purpose == section.purpose
	assert resolved.example == section.example
	assert resolved.purpose_is_default
	assert resolved.example_is_default


def test_set_override_supersedes_default(db_session):
	"""An override replaces the default for the overridden field only."""
	section = schema.SECTIONS[0]
	content.set_override(db_session, section.code, purpose="Custom purpose.")
	db_session.commit()

	resolved = content.resolve_content(db_session, section.code)
	assert resolved.purpose == "Custom purpose."
	assert not resolved.purpose_is_default
	# Example was not overridden, so it still shows the default.
	assert resolved.example == section.example
	assert resolved.example_is_default


def test_set_override_both_fields(db_session):
	"""Both purpose and example can be overridden together."""
	section = schema.SECTIONS[0]
	content.set_override(db_session, section.code, purpose="P override", example="E override")
	db_session.commit()

	resolved = content.resolve_content(db_session, section.code)
	assert resolved.purpose == "P override"
	assert resolved.example == "E override"
	assert not resolved.purpose_is_default
	assert not resolved.example_is_default


def test_empty_string_resets_field_to_default(db_session):
	"""Saving an empty string for a field clears its override."""
	section = schema.SECTIONS[0]
	content.set_override(db_session, section.code, purpose="temp")
	db_session.commit()

	content.set_override(db_session, section.code, purpose="")
	db_session.commit()

	resolved = content.resolve_content(db_session, section.code)
	assert resolved.purpose == section.purpose
	assert resolved.purpose_is_default


def test_reset_section_restores_all_defaults(db_session):
	"""reset_section removes the override row entirely."""
	section = schema.SECTIONS[0]
	content.set_override(db_session, section.code, purpose="P", example="E")
	db_session.commit()

	content.reset_section(db_session, section.code)
	db_session.commit()

	resolved = content.resolve_content(db_session, section.code)
	assert resolved.purpose_is_default
	assert resolved.example_is_default


def test_resolve_all_covers_every_section(db_session):
	"""resolve_all returns an entry for every section in the template."""
	resolved = content.resolve_all(db_session)
	assert set(resolved.keys()) == {s.code for s in schema.SECTIONS}


def test_resolve_all_applies_overrides(db_session):
	"""resolve_all reflects an override that has been set."""
	section = schema.SECTIONS[0]
	content.set_override(db_session, section.code, purpose="Bulk override")
	db_session.commit()

	resolved = content.resolve_all(db_session)
	assert resolved[section.code].purpose == "Bulk override"
	assert not resolved[section.code].purpose_is_default


def test_set_override_rejects_unknown_code(db_session):
	"""An override for an unknown section code raises KeyError."""
	with pytest.raises(KeyError):
		content.set_override(db_session, "ZZ9", purpose="x")


def test_reset_section_unknown_code_raises(db_session):
	"""Resetting an unknown section code raises KeyError."""
	with pytest.raises(KeyError):
		content.reset_section(db_session, "ZZ9")


def test_rubric_resolves_to_default(db_session):
	"""With no override, the resolved rubric equals the schema default."""
	section = schema.SECTIONS[0]
	resolved = content.resolve_content(db_session, section.code)
	assert resolved.rubric == section.rubric
	assert resolved.rubric_is_default


def test_rubric_override_supersedes_default(db_session):
	"""A rubric override replaces the default rubric."""
	section = schema.SECTIONS[0]
	content.set_override(db_session, section.code, rubric=["only point"])
	db_session.commit()

	resolved = content.resolve_content(db_session, section.code)
	assert resolved.rubric == ("only point",)
	assert not resolved.rubric_is_default


def test_empty_rubric_list_resets_to_default(db_session):
	"""An empty rubric list clears the override back to the default."""
	section = schema.SECTIONS[0]
	content.set_override(db_session, section.code, rubric=["temp point"])
	db_session.commit()

	content.set_override(db_session, section.code, rubric=[])
	db_session.commit()

	resolved = content.resolve_content(db_session, section.code)
	assert resolved.rubric == section.rubric
	assert resolved.rubric_is_default


def test_rubric_override_strips_blank_lines(db_session):
	"""Blank lines in the rubric input are dropped."""
	section = schema.SECTIONS[0]
	content.set_override(db_session, section.code, rubric=["one", "  ", "two", ""])
	db_session.commit()

	resolved = content.resolve_content(db_session, section.code)
	assert resolved.rubric == ("one", "two")
