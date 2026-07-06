"""Tests for the repository layer against in-memory SQLite.

These exercise the behaviour the UI and QA layers depend on: profile seeding,
the required-default fallback, percent-complete arithmetic (including the
strip and divide-by-zero rules), code validation on write, and the status /
priority / archive operations.
"""

import pytest

from src.core import repository, schema
from src.core.models import GovernanceFlag, Priority, SubmissionStatus


def test_create_submission_seeds_every_section(db_session):
	"""A new submission gets one answer row per template section."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	answers = repository.get_answers(db_session, submission.id)
	assert len(answers) == len(schema.SECTIONS)


def test_create_submission_without_profile_includes_only_required(db_session):
	"""Without a profile, only REQUIRED sections start included."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	answers = repository.get_answers(db_session, submission.id)
	required = schema.required_section_codes()
	for code, answer in answers.items():
		assert answer.is_included == (code in required)


def test_create_submission_with_profile_uses_profile_codes(db_session):
	"""With a profile, exactly the profile's codes start included."""
	profile = repository.create_profile(db_session, "Lean", included_section_codes=["A1", "B1"])
	db_session.commit()

	submission = repository.create_submission(db_session, "Feature", profile=profile)
	db_session.commit()

	answers = repository.get_answers(db_session, submission.id)
	included = {code for code, answer in answers.items() if answer.is_included}
	assert included == {"A1", "B1"}
	assert submission.profile_id == profile.id


def test_set_answer_persists_text(db_session):
	"""set_answer stores text without changing inclusion."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	repository.set_answer(db_session, submission.id, "A1", "Some answer")
	db_session.commit()

	answers = repository.get_answers(db_session, submission.id)
	assert answers["A1"].answer_text == "Some answer"
	assert answers["A1"].is_included is True


def test_set_answer_rejects_unknown_code(db_session):
	"""set_answer raises on a section code not in the template."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	with pytest.raises(KeyError):
		repository.set_answer(db_session, submission.id, "Z9", "text")


def test_set_inclusion_toggles_flag(db_session):
	"""set_inclusion flips the included flag for a section."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	repository.set_inclusion(db_session, submission.id, "A5", True)
	db_session.commit()
	answers = repository.get_answers(db_session, submission.id)
	assert answers["A5"].is_included is True

	repository.set_inclusion(db_session, submission.id, "A5", False)
	db_session.commit()
	answers = repository.get_answers(db_session, submission.id)
	assert answers["A5"].is_included is False


def test_group_completion_counts_only_answered_included(db_session):
	"""Completion counts included sections with non-empty text."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	repository.set_answer(db_session, submission.id, "A1", "answered")
	repository.set_answer(db_session, submission.id, "A2", "   ")
	db_session.commit()

	completion = repository.group_completion(db_session, submission.id)
	group_a = completion[schema.Group.FEATURE_BUSINESS]
	assert group_a.answered == 1
	assert group_a.included >= 1


def test_group_completion_percent_handles_no_included(db_session):
	"""A group with nothing included reports 0% rather than dividing by zero."""
	profile = repository.create_profile(db_session, "OnlyA1", included_section_codes=["A1"])
	db_session.commit()
	submission = repository.create_submission(db_session, "Feature", profile=profile)
	db_session.commit()

	completion = repository.group_completion(db_session, submission.id)
	group_h = completion[schema.Group.AGENTIC]
	assert group_h.included == 0
	assert group_h.percent == 0


def test_group_completion_percent_is_answered_over_included(db_session):
	"""Percent is answered / included, rounded to a whole number."""
	codes = ["A1", "A2", "A3", "A4"]
	profile = repository.create_profile(db_session, "FourA", included_section_codes=codes)
	db_session.commit()
	submission = repository.create_submission(db_session, "Feature", profile=profile)
	db_session.commit()

	repository.set_answer(db_session, submission.id, "A1", "x")
	repository.set_answer(db_session, submission.id, "A2", "y")
	db_session.commit()

	completion = repository.group_completion(db_session, submission.id)
	group_a = completion[schema.Group.FEATURE_BUSINESS]
	assert group_a.included == 4
	assert group_a.answered == 2
	assert group_a.percent == 50


def test_list_submissions_hides_archived_by_default(db_session):
	"""Archived submissions are excluded unless explicitly requested."""
	active = repository.create_submission(db_session, "Active")
	archived = repository.create_submission(db_session, "Archived")
	db_session.commit()
	repository.set_status(db_session, archived.id, SubmissionStatus.ARCHIVED)
	db_session.commit()

	default_list = repository.list_submissions(db_session)
	assert active in default_list
	assert archived not in default_list

	full_list = repository.list_submissions(db_session, include_archived=True)
	assert archived in full_list


def test_set_status_and_priority(db_session):
	"""Status and priority can be set on a submission."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	repository.set_status(db_session, submission.id, SubmissionStatus.SUBMITTED)
	repository.set_priority(db_session, submission.id, Priority.HIGH)
	db_session.commit()

	refreshed = repository.get_submission(db_session, submission.id)
	assert refreshed.status is SubmissionStatus.SUBMITTED
	assert refreshed.priority is Priority.HIGH


def test_set_status_raises_for_missing_submission(db_session):
	"""Operating on a non-existent submission raises KeyError."""
	import uuid

	with pytest.raises(KeyError):
		repository.set_status(db_session, uuid.uuid4(), SubmissionStatus.DRAFT)


def test_set_priority_raises_for_missing_submission(db_session):
	"""set_priority raises KeyError for an unknown submission."""
	import uuid

	with pytest.raises(KeyError):
		repository.set_priority(db_session, uuid.uuid4(), None)


def test_get_submission_returns_none_when_missing(db_session):
	"""get_submission returns None for an unknown id."""
	import uuid

	assert repository.get_submission(db_session, uuid.uuid4()) is None


def test_create_profile_rejects_unknown_code(db_session):
	"""A profile cannot reference a section code that does not exist."""
	with pytest.raises(KeyError):
		repository.create_profile(db_session, "Bad", included_section_codes=["A1", "Z9"])


def test_list_profiles_orders_by_name(db_session):
	"""Profiles come back ordered by name."""
	repository.create_profile(db_session, "Zeta", included_section_codes=["A1"])
	repository.create_profile(db_session, "Alpha", included_section_codes=["A1"])
	db_session.commit()

	names = [profile.name for profile in repository.list_profiles(db_session)]
	assert names == sorted(names)


def test_get_profile_returns_none_when_missing(db_session):
	"""get_profile returns None for an unknown id."""
	import uuid

	assert repository.get_profile(db_session, uuid.uuid4()) is None


def test_update_profile_changes_fields_and_codes(db_session):
	"""update_profile rewrites name, description, and included codes."""
	profile = repository.create_profile(
		db_session, "Original", included_section_codes=["A1"], description="first"
	)
	db_session.commit()

	repository.update_profile(
		db_session,
		profile.id,
		"Renamed",
		included_section_codes=["A1", "B1"],
		description="second",
	)
	db_session.commit()

	refreshed = repository.get_profile(db_session, profile.id)
	assert refreshed.name == "Renamed"
	assert refreshed.description == "second"
	assert sorted(refreshed.included_section_codes) == ["A1", "B1"]


def test_update_profile_rejects_unknown_code(db_session):
	"""update_profile raises if any code is not a known section."""
	profile = repository.create_profile(db_session, "P", included_section_codes=["A1"])
	db_session.commit()

	with pytest.raises(KeyError):
		repository.update_profile(db_session, profile.id, "P", included_section_codes=["ZZ9"])


def test_update_profile_raises_for_missing_profile(db_session):
	"""update_profile raises KeyError for an unknown profile id."""
	import uuid

	with pytest.raises(KeyError):
		repository.update_profile(db_session, uuid.uuid4(), "P", included_section_codes=["A1"])


def test_delete_submission_removes_submission_and_answers(db_session):
	"""Deleting a submission removes it and all its answer rows."""
	submission = repository.create_submission(db_session, "To Delete")
	submission_id = submission.id
	db_session.commit()

	assert repository.get_submission(db_session, submission_id) is not None
	assert len(repository.get_answers(db_session, submission_id)) > 0

	repository.delete_submission(db_session, submission_id)
	db_session.commit()

	assert repository.get_submission(db_session, submission_id) is None
	assert len(repository.get_answers(db_session, submission_id)) == 0


def test_delete_submission_removes_qa_result(db_session):
	"""Deleting a submission that has a QA result removes the QA row too."""
	from src.core.qa import FakeGrader, SectionInput, assess_submission

	submission = repository.create_submission(db_session, "With QA")
	submission_id = submission.id
	db_session.commit()

	inputs = [
		SectionInput(
			code="A1",
			name="Feature Description",
			purpose="Describe it",
			rubric=("Covers the what",),
			answer_text="A clear description of the feature.",
		)
	]
	assessment = assess_submission(inputs, FakeGrader())
	repository.save_qa_result(db_session, submission_id, assessment)
	db_session.commit()

	assert repository.get_qa_result(db_session, submission_id) is not None

	repository.delete_submission(db_session, submission_id)
	db_session.commit()

	assert repository.get_submission(db_session, submission_id) is None
	assert repository.get_qa_result(db_session, submission_id) is None


def test_delete_submission_raises_for_missing(db_session):
	"""delete_submission raises KeyError for an unknown submission id."""
	import uuid

	with pytest.raises(KeyError):
		repository.delete_submission(db_session, uuid.uuid4())


def test_set_answer_creates_row_when_missing(db_session):
	"""set_answer recreates the answer row if it does not exist.

	create_submission seeds every section, so the missing-row branch is only
	reached if a row is absent. We delete one to force that path and confirm
	set_answer rebuilds it with the given text.
	"""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	answers = repository.get_answers(db_session, submission.id)
	db_session.delete(answers["A1"])
	db_session.commit()

	repository.set_answer(db_session, submission.id, "A1", "rebuilt")
	db_session.commit()

	refreshed = repository.get_answers(db_session, submission.id)
	assert refreshed["A1"].answer_text == "rebuilt"


def test_set_inclusion_creates_row_when_missing(db_session):
	"""set_inclusion recreates the answer row if it does not exist."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	answers = repository.get_answers(db_session, submission.id)
	db_session.delete(answers["B1"])
	db_session.commit()

	repository.set_inclusion(db_session, submission.id, "B1", True)
	db_session.commit()

	refreshed = repository.get_answers(db_session, submission.id)
	assert refreshed["B1"].is_included is True


def test_set_governance_flags_persists_and_validates(db_session):
	"""Governance flags are stored, and an invalid flag is rejected."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	repository.set_governance_flags(
		db_session,
		submission.id,
		[GovernanceFlag.AIGB.value, GovernanceFlag.SECURITY_REVIEW.value],
	)
	db_session.commit()

	refreshed = repository.get_submission(db_session, submission.id)
	assert GovernanceFlag.AIGB.value in refreshed.governance_flags
	assert GovernanceFlag.SECURITY_REVIEW.value in refreshed.governance_flags

	with pytest.raises(ValueError):
		repository.set_governance_flags(db_session, submission.id, ["not_a_flag"])


def test_set_governance_flags_raises_for_missing_submission(db_session):
	"""Setting flags on an unknown submission raises KeyError."""
	import uuid

	with pytest.raises(KeyError):
		repository.set_governance_flags(db_session, uuid.uuid4(), [])


def test_update_metadata_persists(db_session):
	"""submitted_by and version are updated together."""
	submission = repository.create_submission(db_session, "Feature")
	db_session.commit()

	repository.update_metadata(db_session, submission.id, "Tom · Architect", "2.1")
	db_session.commit()

	refreshed = repository.get_submission(db_session, submission.id)
	assert refreshed.submitted_by == "Tom · Architect"
	assert refreshed.version == "2.1"


def test_update_metadata_raises_for_missing_submission(db_session):
	"""update_metadata raises KeyError for an unknown submission."""
	import uuid

	with pytest.raises(KeyError):
		repository.update_metadata(db_session, uuid.uuid4(), "x", "1.0")
