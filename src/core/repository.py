"""Persistence operations for DesignLedger.

This module is a set of stateless functions, each taking an explicit Session.
The caller owns the transaction boundary (commit / rollback): the UI layer
knows when a unit of work is complete, so it decides when to commit. Keeping
these as plain functions rather than a session-holding class avoids coupling
object lifetime to session lifetime, which matters under Streamlit's rerun
model, and keeps every function trivially testable.

Section codes are validated against the in-code schema on write, since they are
not a database foreign key (see models.SectionAnswer). A bad code therefore
cannot reach the table.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core import schema
from src.core.models import (
	GovernanceFlag,
	Priority,
	Profile,
	QAResult,
	SectionAnswer,
	Submission,
	SubmissionStatus,
)


@dataclass(frozen=True)
class GroupCompletion:
	"""Completion counts for one group within a submission.

	Attributes:
		group:    The group these counts describe.
		included: How many of the group's sections are included.
		answered: How many included sections have non-empty answer text.
	"""

	group: schema.Group
	included: int
	answered: int

	@property
	def percent(self) -> int:
		"""Return completion as a whole-number percent, 0 when nothing included.

		An excluded section never counts, so the denominator is the number of
		included sections, not the total. A group with nothing included reads
		as 0% rather than dividing by zero.
		"""
		if self.included == 0:
			return 0
		return round(100 * self.answered / self.included)


def _seed_included_codes(profile: Profile | None) -> set[str]:
	"""Return the set of section codes that start included for a new submission.

	With a profile, the profile's included codes are used. Without one, the
	fallback is the schema's REQUIRED sections (required-included, rest opt-in).

	Args:
		profile: The profile to seed from, or None for the required-only default.

	Returns:
		The set of codes to mark included.
	"""
	if profile is None:
		return set(schema.required_section_codes())
	return set(profile.included_section_codes)


def create_submission(
	session: Session,
	feature_name: str,
	submitted_by: str = "",
	profile: Profile | None = None,
) -> Submission:
	"""Create a submission and materialize an answer row for every section.

	A row is created for every section in the template, included or not, so
	that toggling inclusion later is a flag update rather than an insert or
	delete. Inclusion is seeded from the profile, or from the required-section
	default when no profile is given.

	Args:
		session:      The active session. The caller commits.
		feature_name: The submission's feature name; must be non-empty.
		submitted_by: Optional author string.
		profile:      Optional profile to seed inclusion from.

	Returns:
		The newly created (flushed, not yet committed) Submission.
	"""
	assert feature_name.strip(), "feature_name must be non-empty"

	submission = Submission(
		feature_name=feature_name,
		submitted_by=submitted_by,
		profile_id=profile.id if profile is not None else None,
	)
	session.add(submission)
	session.flush()

	included_codes = _seed_included_codes(profile)
	for section in schema.SECTIONS:
		session.add(
			SectionAnswer(
				submission_id=submission.id,
				section_code=section.code,
				is_included=section.code in included_codes,
			)
		)
	session.flush()
	return submission


def get_submission(session: Session, submission_id: uuid.UUID) -> Submission | None:
	"""Return a submission by id, or None if it does not exist.

	Args:
		session:       The active session.
		submission_id: The submission's UUID.

	Returns:
		The Submission, or None.
	"""
	return session.get(Submission, submission_id)


def list_submissions(
	session: Session,
	include_archived: bool = False,
) -> list[Submission]:
	"""Return submissions, newest first, for the admin list.

	Args:
		session:          The active session.
		include_archived: When False (default), archived submissions are hidden.

	Returns:
		Submissions ordered by creation time descending.
	"""
	query = select(Submission).order_by(Submission.created_at.desc())
	if not include_archived:
		query = query.where(Submission.status != SubmissionStatus.ARCHIVED)
	return list(session.scalars(query))


def _get_answer(
	session: Session,
	submission_id: uuid.UUID,
	section_code: str,
) -> SectionAnswer | None:
	"""Return the answer row for a (submission, section), or None."""
	query = select(SectionAnswer).where(
		SectionAnswer.submission_id == submission_id,
		SectionAnswer.section_code == section_code,
	)
	return session.scalars(query).one_or_none()


def set_answer(
	session: Session,
	submission_id: uuid.UUID,
	section_code: str,
	answer_text: str,
) -> SectionAnswer:
	"""Set the answer text for a section, creating the row if needed.

	Validates the section code against the in-code schema, so an unknown code
	cannot be written. Setting an answer does not change inclusion; a section
	can hold text while excluded, and the text is preserved if it is later
	re-included.

	Args:
		session:       The active session. The caller commits.
		submission_id: The submission's UUID.
		section_code:  A valid section code.
		answer_text:   The answer text to store.

	Returns:
		The updated or created answer row.

	Raises:
		KeyError: If section_code is not a known section.
	"""
	schema.get_section(section_code)

	answer = _get_answer(session, submission_id, section_code)
	if answer is None:
		answer = SectionAnswer(
			submission_id=submission_id,
			section_code=section_code,
		)
		session.add(answer)
	answer.answer_text = answer_text
	session.flush()
	return answer


def set_inclusion(
	session: Session,
	submission_id: uuid.UUID,
	section_code: str,
	is_included: bool,
) -> SectionAnswer:
	"""Set whether a section is included in a submission.

	Validates the section code. Creates the answer row if it does not yet
	exist, so inclusion can be toggled before any text is entered.

	Args:
		session:       The active session. The caller commits.
		submission_id: The submission's UUID.
		section_code:  A valid section code.
		is_included:   Whether the section is included.

	Returns:
		The updated or created answer row.

	Raises:
		KeyError: If section_code is not a known section.
	"""
	schema.get_section(section_code)

	answer = _get_answer(session, submission_id, section_code)
	if answer is None:
		answer = SectionAnswer(
			submission_id=submission_id,
			section_code=section_code,
		)
		session.add(answer)
	answer.is_included = is_included
	session.flush()
	return answer


def get_answers(
	session: Session,
	submission_id: uuid.UUID,
) -> dict[str, SectionAnswer]:
	"""Return all answer rows for a submission, keyed by section code.

	Args:
		session:       The active session.
		submission_id: The submission's UUID.

	Returns:
		A mapping of section code to its answer row.
	"""
	query = select(SectionAnswer).where(SectionAnswer.submission_id == submission_id)
	return {answer.section_code: answer for answer in session.scalars(query)}


def group_completion(
	session: Session,
	submission_id: uuid.UUID,
) -> dict[schema.Group, GroupCompletion]:
	"""Return per-group completion for a submission.

	A section counts as answered when it is included and its answer text is
	non-empty after stripping whitespace, so a section left as a placeholder
	does not inflate the count. This is the single source of completion truth
	for both the form's group headers and the QA roll-up.

	Args:
		session:       The active session.
		submission_id: The submission's UUID.

	Returns:
		A mapping of group to its GroupCompletion.
	"""
	answers = get_answers(session, submission_id)

	result: dict[schema.Group, GroupCompletion] = {}
	for group in schema.Group:
		included = 0
		answered = 0
		for section in schema.sections_in_group(group):
			answer = answers.get(section.code)
			if answer is None or not answer.is_included:
				continue
			included += 1
			if answer.answer_text.strip():
				answered += 1
		result[group] = GroupCompletion(
			group=group,
			included=included,
			answered=answered,
		)
	return result


def set_status(
	session: Session,
	submission_id: uuid.UUID,
	status: SubmissionStatus,
) -> Submission:
	"""Set a submission's lifecycle status.

	Args:
		session:       The active session. The caller commits.
		submission_id: The submission's UUID.
		status:        The new status.

	Returns:
		The updated submission.

	Raises:
		KeyError: If the submission does not exist.
	"""
	submission = session.get(Submission, submission_id)
	if submission is None:
		raise KeyError(f"No submission with id {submission_id}")
	submission.status = status
	session.flush()
	return submission


def set_priority(
	session: Session,
	submission_id: uuid.UUID,
	priority: Priority | None,
) -> Submission:
	"""Set a submission's priority.

	Args:
		session:       The active session. The caller commits.
		submission_id: The submission's UUID.
		priority:      The new priority, or None to clear it.

	Returns:
		The updated submission.

	Raises:
		KeyError: If the submission does not exist.
	"""
	submission = session.get(Submission, submission_id)
	if submission is None:
		raise KeyError(f"No submission with id {submission_id}")
	submission.priority = priority
	session.flush()
	return submission


def set_governance_flags(
	session: Session,
	submission_id: uuid.UUID,
	flags: list[str],
) -> Submission:
	"""Set a submission's governance review flags.

	Validates each flag against the GovernanceFlag enum so an unknown flag
	cannot be stored.

	Args:
		session:       The active session. The caller commits.
		submission_id: The submission's UUID.
		flags:         The flag values to store.

	Returns:
		The updated submission.

	Raises:
		KeyError:   If the submission does not exist.
		ValueError: If any flag is not a valid GovernanceFlag value.
	"""
	submission = session.get(Submission, submission_id)
	if submission is None:
		raise KeyError(f"No submission with id {submission_id}")
	validated = [GovernanceFlag(flag).value for flag in flags]
	submission.governance_flags = validated
	session.flush()
	return submission


def update_metadata(
	session: Session,
	submission_id: uuid.UUID,
	submitted_by: str,
	version: str,
) -> Submission:
	"""Update a submission's submitted-by and version fields.

	Args:
		session:       The active session. The caller commits.
		submission_id: The submission's UUID.
		submitted_by:  The author string.
		version:       The version string.

	Returns:
		The updated submission.

	Raises:
		KeyError: If the submission does not exist.
	"""
	submission = session.get(Submission, submission_id)
	if submission is None:
		raise KeyError(f"No submission with id {submission_id}")
	submission.submitted_by = submitted_by
	submission.version = version
	session.flush()
	return submission


def create_profile(
	session: Session,
	name: str,
	included_section_codes: list[str],
	description: str = "",
) -> Profile:
	"""Create a reusable inclusion profile.

	Validates every code against the in-code schema, so a profile cannot
	reference a section that does not exist.

	Args:
		session:                The active session. The caller commits.
		name:                   Unique profile name; must be non-empty.
		included_section_codes: Codes to mark included by default.
		description:            Optional description.

	Returns:
		The newly created profile.

	Raises:
		KeyError: If any code is not a known section.
	"""
	assert name.strip(), "Profile name must be non-empty"
	for code in included_section_codes:
		schema.get_section(code)

	profile = Profile(
		name=name,
		description=description,
		included_section_codes=list(included_section_codes),
	)
	session.add(profile)
	session.flush()
	return profile


def list_profiles(session: Session) -> list[Profile]:
	"""Return all profiles, ordered by name.

	Args:
		session: The active session.

	Returns:
		Profiles ordered by name ascending.
	"""
	query = select(Profile).order_by(Profile.name.asc())
	return list(session.scalars(query))


def get_profile(session: Session, profile_id: uuid.UUID) -> Profile | None:
	"""Return a profile by id, or None if it does not exist.

	Args:
		session:    The active session.
		profile_id: The profile's UUID.

	Returns:
		The Profile, or None.
	"""
	return session.get(Profile, profile_id)


def update_profile(
	session: Session,
	profile_id: uuid.UUID,
	name: str,
	included_section_codes: list[str],
	description: str = "",
) -> Profile:
	"""Update an existing profile's name, description, and included sections.

	Validates every code against the in-code schema, so an edit cannot introduce
	a section that does not exist. Editing a profile only affects submissions
	created from it afterwards; submissions already created are independent.

	Args:
		session:                The active session. The caller commits.
		profile_id:             The profile's UUID.
		name:                   The new (non-empty) name.
		included_section_codes: The new set of included codes.
		description:            The new description.

	Returns:
		The updated profile.

	Raises:
		KeyError: If the profile does not exist, or any code is unknown.
	"""
	assert name.strip(), "Profile name must be non-empty"
	profile = session.get(Profile, profile_id)
	if profile is None:
		raise KeyError(f"No profile with id {profile_id}")
	for code in included_section_codes:
		schema.get_section(code)

	profile.name = name
	profile.description = description
	profile.included_section_codes = list(included_section_codes)
	session.flush()
	return profile


def delete_submission(session: Session, submission_id: uuid.UUID) -> None:
	"""Permanently delete a submission and all its associated data.

	Deletes the QA result first (no SQLAlchemy cascade from Submission to
	QAResult), then the submission itself (which cascades to section answers).
	This action is irreversible.

	Args:
		session:       The active session. The caller commits.
		submission_id: The submission's UUID.

	Raises:
		KeyError: If the submission does not exist.
	"""
	submission = session.get(Submission, submission_id)
	if submission is None:
		raise KeyError(f"No submission with id {submission_id}")

	qa_result = get_qa_result(session, submission_id)
	if qa_result is not None:
		session.delete(qa_result)
		session.flush()

	session.delete(submission)
	session.flush()


def save_qa_result(
	session: Session,
	submission_id: uuid.UUID,
	assessment,
) -> QAResult:
	"""Store (or replace) the most recent QA result for a submission.

	One QA result row exists per submission. Running QA again overwrites the
	prior result in place rather than accumulating history, matching the
	"store most recent" decision. The per-section detail is serialised from the
	assessment's SectionAssessment objects via their to_dict().

	Args:
		session:       The active session. The caller commits.
		submission_id: The submission's UUID.
		assessment:    A qa.SubmissionAssessment to persist.

	Returns:
		The saved (created or updated) QAResult row.
	"""
	result = session.scalars(
		select(QAResult).where(QAResult.submission_id == submission_id)
	).one_or_none()
	if result is None:
		result = QAResult(submission_id=submission_id)
		session.add(result)

	result.overall_score = assessment.overall_score
	result.graded_section_count = assessment.graded_section_count
	result.sections = [section.to_dict() for section in assessment.sections]
	session.flush()
	return result


def get_qa_result(
	session: Session,
	submission_id: uuid.UUID,
) -> QAResult | None:
	"""Return the stored QA result for a submission, or None if never run.

	Args:
		session:       The active session.
		submission_id: The submission's UUID.

	Returns:
		The QAResult, or None.
	"""
	return session.scalars(
		select(QAResult).where(QAResult.submission_id == submission_id)
	).one_or_none()
