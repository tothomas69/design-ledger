"""Tests for the ORM models and the db engine layer.

These run against in-memory SQLite via the db_session fixture. They exercise
the structural guarantees the application relies on: the unique constraint on
(submission, section_code), default values, the cascade from submission to its
answers, the profile code-list round-trip, and enum storage. They also cover
the db module's URL-resolution and engine-construction helpers.
"""

import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from src.core import db
from src.core.models import (
	Priority,
	Profile,
	SectionAnswer,
	Submission,
	SubmissionStatus,
)


def test_submission_defaults(db_session):
	"""A minimal submission gets sensible defaults on flush."""
	submission = Submission(feature_name="AI-Assisted Alert Triage")
	db_session.add(submission)
	db_session.commit()

	assert isinstance(submission.id, uuid.UUID)
	assert submission.status is SubmissionStatus.DRAFT
	assert submission.version == "1.0"
	assert submission.submitted_by == ""
	assert submission.priority is None
	assert submission.created_at is not None
	assert submission.updated_at is not None


def test_section_answer_inclusion_defaults_true(db_session):
	"""A section answer defaults to included with empty text."""
	submission = Submission(feature_name="Feature X")
	db_session.add(submission)
	db_session.flush()

	answer = SectionAnswer(submission_id=submission.id, section_code="A1")
	db_session.add(answer)
	db_session.commit()

	assert answer.is_included is True
	assert answer.answer_text == ""


def test_duplicate_section_code_per_submission_rejected(db_session):
	"""The same section code cannot appear twice for one submission."""
	submission = Submission(feature_name="Feature Y")
	db_session.add(submission)
	db_session.flush()

	db_session.add(SectionAnswer(submission_id=submission.id, section_code="B2"))
	db_session.commit()

	db_session.add(SectionAnswer(submission_id=submission.id, section_code="B2"))
	with pytest.raises(IntegrityError):
		db_session.commit()


def test_same_section_code_allowed_across_submissions(db_session):
	"""Two different submissions may each have the same section code."""
	first = Submission(feature_name="First")
	second = Submission(feature_name="Second")
	db_session.add_all([first, second])
	db_session.flush()

	db_session.add(SectionAnswer(submission_id=first.id, section_code="C1"))
	db_session.add(SectionAnswer(submission_id=second.id, section_code="C1"))
	db_session.commit()

	assert len(first.answers) == 1
	assert len(second.answers) == 1


def test_deleting_submission_cascades_to_answers(db_session):
	"""Deleting a submission removes its answers."""
	submission = Submission(feature_name="Cascade Test")
	db_session.add(submission)
	db_session.flush()
	db_session.add(SectionAnswer(submission_id=submission.id, section_code="D1"))
	db_session.commit()

	db_session.delete(submission)
	db_session.commit()

	assert db_session.query(SectionAnswer).count() == 0


def test_profile_code_list_round_trip(db_session):
	"""A profile's included section codes survive a write/read cycle."""
	codes = ["A1", "A2", "H1", "H2", "H3"]
	profile = Profile(name="AI/Agentic Feature", included_section_codes=codes)
	db_session.add(profile)
	db_session.commit()
	db_session.refresh(profile)

	assert profile.included_section_codes == codes
	assert profile.description == ""


def test_submission_links_to_profile(db_session):
	"""A submission can reference a profile, and the relationship resolves."""
	profile = Profile(name="API Feature", included_section_codes=["A1"])
	db_session.add(profile)
	db_session.flush()

	submission = Submission(feature_name="Linked", profile_id=profile.id)
	db_session.add(submission)
	db_session.commit()

	assert submission.profile is profile
	assert submission in profile.submissions


def test_priority_enum_persists(db_session):
	"""A priority enum value is stored and read back as the enum."""
	submission = Submission(feature_name="Prioritised", priority=Priority.HIGH)
	db_session.add(submission)
	db_session.commit()
	db_session.refresh(submission)

	assert submission.priority is Priority.HIGH


def test_get_database_url_reads_environment(monkeypatch):
	"""get_database_url returns the configured value."""
	monkeypatch.setenv(db.DATABASE_URL_ENV_VAR, "postgresql+psycopg2://x/y")
	assert db.get_database_url() == "postgresql+psycopg2://x/y"


def test_get_database_url_raises_when_unset(monkeypatch):
	"""get_database_url fails loudly when the variable is missing."""
	monkeypatch.delenv(db.DATABASE_URL_ENV_VAR, raising=False)
	with pytest.raises(RuntimeError):
		db.get_database_url()


def test_build_engine_handles_sqlite_url():
	"""build_engine constructs an engine for an in-memory SQLite URL."""
	engine = db.build_engine("sqlite:///:memory:")
	assert engine is not None
	engine.dispose()
