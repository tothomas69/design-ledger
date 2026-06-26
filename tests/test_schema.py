"""Tests for the static intake template definition in src.core.schema.

These tests guard the structural contract the rest of the application relies
on: stable codes, correct grouping, populated guidance, and the helper
lookups. They intentionally assert on invariants (every section has a rubric,
codes are unique) rather than on exact wording, so the guidance text can be
edited without breaking the suite.
"""

import pytest
from pydantic import ValidationError

from src.core.schema import (
	GROUP_DESCRIPTIONS,
	GROUP_TITLES,
	SECTIONS,
	SECTIONS_BY_CODE,
	Group,
	Requirement,
	Section,
	get_section,
	required_section_codes,
	sections_in_group,
)

EXPECTED_SECTION_COUNT = 33


def test_section_count_matches_template():
	"""The assembled template has exactly the expected number of sections."""
	assert len(SECTIONS) == EXPECTED_SECTION_COUNT


def test_section_codes_are_unique():
	"""No two sections share a code."""
	codes = [section.code for section in SECTIONS]
	assert len(codes) == len(set(codes)), "Section codes must be globally unique"


def test_lookup_index_covers_every_section():
	"""SECTIONS_BY_CODE indexes every section exactly once."""
	assert len(SECTIONS_BY_CODE) == len(SECTIONS)
	for section in SECTIONS:
		assert SECTIONS_BY_CODE[section.code] is section


def test_every_group_has_at_least_one_section():
	"""Each defined group is represented in the template."""
	for group in Group:
		assert sections_in_group(group), f"Group {group.name} has no sections"


def test_every_group_has_a_title_and_description():
	"""Display metadata exists for every group."""
	for group in Group:
		assert GROUP_TITLES[group]
		assert GROUP_DESCRIPTIONS[group]


def test_agentic_group_is_present_and_required():
	"""The agentic group exists and its sections are all required."""
	agentic = sections_in_group(Group.AGENTIC)
	assert len(agentic) == 6
	for section in agentic:
		assert section.requirement is Requirement.REQUIRED


def test_every_section_has_guidance_content():
	"""Purpose, example, and a non-empty rubric exist for every section."""
	for section in SECTIONS:
		assert section.purpose.strip(), f"{section.code} missing purpose"
		assert section.example.strip(), f"{section.code} missing example"
		assert section.rubric, f"{section.code} missing rubric"
		for item in section.rubric:
			assert item.strip(), f"{section.code} has an empty rubric item"


def test_get_section_returns_definition():
	"""get_section returns the matching definition for a known code."""
	section = get_section("A1")
	assert section.code == "A1"
	assert section.group is Group.FEATURE_BUSINESS


def test_get_section_raises_on_unknown_code():
	"""get_section raises KeyError for a code not in the template."""
	with pytest.raises(KeyError):
		get_section("Z9")


def test_sections_in_group_preserves_order():
	"""sections_in_group returns sections in their defined order."""
	group_a = sections_in_group(Group.FEATURE_BUSINESS)
	codes = [section.code for section in group_a]
	assert codes == sorted(codes), "Group A codes should be in ascending order"


def test_required_section_codes_are_all_required():
	"""required_section_codes returns only and all REQUIRED section codes."""
	required = required_section_codes()
	for code in required:
		assert SECTIONS_BY_CODE[code].requirement is Requirement.REQUIRED
	for section in SECTIONS:
		if section.requirement is Requirement.REQUIRED:
			assert section.code in required


def test_section_is_frozen():
	"""A Section cannot be mutated after construction."""
	section = get_section("A1")
	with pytest.raises(ValidationError):
		section.name = "changed"


def test_section_code_must_match_group_letter():
	"""Constructing a section whose code disagrees with its group fails."""
	with pytest.raises((ValidationError, AssertionError)):
		Section(
			code="B1",
			group=Group.FEATURE_BUSINESS,
			name="Mismatched",
			requirement=Requirement.REQUIRED,
			purpose="x",
			example="y",
			rubric=("z",),
		)
