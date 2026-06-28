"""SQLAlchemy ORM models for DesignLedger persistence.

Three tables:
	submissions       The queryable metadata for one architecture feature
	                  request (name, who, status, priority, profile).
	section_answers   One row per section per submission, carrying whether the
	                  section is included in this submission and its answer text.
	profiles          A reusable preset naming which sections are included by
	                  default for a given architecture type.

Design notes worth knowing before extending this module:

	Section codes are not a foreign key. The section *definitions* live in
	code (src.core.schema), not in a table, because they are a versioned
	contract rather than user data. section_answers.section_code is therefore
	a plain string, validated against schema.SECTIONS_BY_CODE at the
	application layer. This is a deliberate seam, not an oversight.

	One answer per section, for now. The unique constraint on
	(submission_id, section_code) enforces this. If repeatable sections are
	ever needed, relaxing that constraint is the change — the rest of the
	model does not assume single-answer.

	UUID primary keys, stored portably. Postgres has a native UUID type and
	SQLite does not, so we use SQLAlchemy's Uuid type which maps to native
	UUID on Postgres and a CHAR(32) on SQLite. The same model therefore works
	for both the Postgres dev/prod target and the in-memory SQLite test suite.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
	JSON,
	DateTime,
	ForeignKey,
	String,
	Text,
	UniqueConstraint,
	Uuid,
)
from sqlalchemy import (
	Enum as SQLEnum,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utc_now() -> datetime:
	"""Return the current time as a timezone-aware UTC datetime.

	Centralised so every timestamp column uses the same source, keeping all
	stored times in UTC per the project's time-handling standard.
	"""
	return datetime.now(timezone.utc)


def _new_uuid() -> uuid.UUID:
	"""Return a fresh random UUID for use as a primary key."""
	return uuid.uuid4()


class Base(DeclarativeBase):
	"""Declarative base for all ORM models. Alembic targets its metadata."""


class SubmissionStatus(str, Enum):
	"""Lifecycle state of a submission.

	DRAFT       Being filled in.
	IN_REVIEW   Under review by a reader.
	SUBMITTED   Handed to product.
	APPROVED    Accepted for delivery.
	ARCHIVED    Soft-deleted; retained in the ledger but out of active views.
	"""

	DRAFT = "draft"
	IN_REVIEW = "in_review"
	SUBMITTED = "submitted"
	APPROVED = "approved"
	ARCHIVED = "archived"


class Priority(str, Enum):
	"""Priority level of a submission, matching the intake template chips."""

	CRITICAL = "critical"
	HIGH = "high"
	MEDIUM = "medium"
	LOW = "low"


class GovernanceFlag(str, Enum):
	"""Formal review bodies a submission may flag as triggered.

	Stored as a JSON list of these values on the submission. A feature can
	trigger several at once (e.g. AIGB and Security Review), so this is a
	multi-select rather than a single value.
	"""

	AIGB = "aigb"
	ARCHITECTURE_REVIEW_BOARD = "architecture_review_board"
	SECURITY_REVIEW = "security_review"
	LEGAL_COMPLIANCE = "legal_compliance"
	EXTERNAL_REGULATORY = "external_regulatory"
	NONE_REQUIRED = "none_required"
	OTHER = "other"


GOVERNANCE_FLAG_LABELS: dict[GovernanceFlag, str] = {
	GovernanceFlag.AIGB: "AIGB / AI Governance",
	GovernanceFlag.ARCHITECTURE_REVIEW_BOARD: "Architecture Review Board",
	GovernanceFlag.SECURITY_REVIEW: "Security Review",
	GovernanceFlag.LEGAL_COMPLIANCE: "Legal / Compliance",
	GovernanceFlag.EXTERNAL_REGULATORY: "External Regulatory",
	GovernanceFlag.NONE_REQUIRED: "None Required",
	GovernanceFlag.OTHER: "Other",
}


class Profile(Base):
	"""A reusable preset of which sections are included by default.

	A profile (e.g. "API Feature", "AI/Agentic Feature") seeds a new
	submission's included sections. The included codes are stored as a JSON
	array of section-code strings rather than a relational child table,
	because the list is a set of codes validated against the in-code schema,
	not independently editable relational rows.
	"""

	__tablename__ = "profiles"

	id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_new_uuid)
	name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
	description: Mapped[str] = mapped_column(Text, default="", nullable=False)
	included_section_codes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
	created_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), default=_utc_now, nullable=False
	)

	submissions: Mapped[list[Submission]] = relationship(back_populates="profile")


class SectionContentOverride(Base):
	"""A runtime override of a section's guidance content.

	The section *definitions* (purpose, example, rubric) live in code
	(src.core.schema) as the seed defaults. This table stores edits that
	supersede those defaults at runtime, so guidance can be curated without a
	code change. One row per section, keyed by the section code.

	Every field is nullable: a NULL column means "no override, fall back to the
	code default" for that field specifically. A section can therefore override
	its purpose while leaving its example at the default. An unedited section
	has no row at all and resolves entirely to code defaults.

	The edit is global: it changes the canonical guidance everywhere the section
	is shown, not for one submission. section_code is the primary key and is
	validated against the in-code schema at the application layer, consistent
	with the section-codes-are-not-a-foreign-key decision elsewhere.
	"""

	__tablename__ = "section_content_overrides"

	section_code: Mapped[str] = mapped_column(String(4), primary_key=True)
	purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
	example: Mapped[str | None] = mapped_column(Text, nullable=True)
	rubric: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
	updated_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
	)


class Submission(Base):
	"""The queryable metadata for one architecture feature request.

	Prose answers live in the related section_answers rows; this table holds
	only the fields worth filtering and sorting on.
	"""

	__tablename__ = "submissions"

	id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_new_uuid)
	feature_name: Mapped[str] = mapped_column(String(300), nullable=False)
	submitted_by: Mapped[str] = mapped_column(String(200), default="", nullable=False)
	version: Mapped[str] = mapped_column(String(40), default="1.0", nullable=False)
	status: Mapped[SubmissionStatus] = mapped_column(
		SQLEnum(SubmissionStatus, native_enum=False, length=20),
		default=SubmissionStatus.DRAFT,
		nullable=False,
	)
	priority: Mapped[Priority | None] = mapped_column(
		SQLEnum(Priority, native_enum=False, length=20), nullable=True
	)
	governance_flags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
	profile_id: Mapped[uuid.UUID | None] = mapped_column(
		Uuid, ForeignKey("profiles.id"), nullable=True
	)
	created_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), default=_utc_now, nullable=False
	)
	updated_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
	)

	profile: Mapped[Profile | None] = relationship(back_populates="submissions")
	answers: Mapped[list[SectionAnswer]] = relationship(
		back_populates="submission",
		cascade="all, delete-orphan",
	)


class SectionAnswer(Base):
	"""One section's inclusion state and answer text for a submission.

	A row exists for a (submission, section) pair once the section has been
	included or answered. The is_included flag drives percent-complete:
	completion is answered / included, so an excluded section never counts
	against a submission.
	"""

	__tablename__ = "section_answers"
	__table_args__ = (
		UniqueConstraint(
			"submission_id",
			"section_code",
			name="uq_section_answer_submission_code",
		),
	)

	id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_new_uuid)
	submission_id: Mapped[uuid.UUID] = mapped_column(
		Uuid, ForeignKey("submissions.id"), nullable=False
	)
	section_code: Mapped[str] = mapped_column(String(4), nullable=False)
	is_included: Mapped[bool] = mapped_column(default=True, nullable=False)
	answer_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
	created_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), default=_utc_now, nullable=False
	)
	updated_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
	)

	submission: Mapped[Submission] = relationship(back_populates="answers")


class QAResult(Base):
	"""The most recent quality-assessment result for a submission.

	One row per submission (submission_id is unique): running QA again replaces
	the previous result rather than accumulating history. The per-section detail
	is stored as a JSON list so the whole audit can be loaded in one read and
	rendered without re-grading.

	The shape of each section entry in `sections` mirrors qa.SectionAssessment:
		{
			"code": "A1",
			"name": "Feature Description",
			"graded": true,                # False when the rules pass gated it
			"score": 0-100 | null,        # null when not AI-graded
			"rules_findings": [...],       # cheap checks that fired
			"rubric_findings": [...],      # AI per-rubric-point notes
			"suggestions": [...],          # AI improvement suggestions
		}

	overall_score is the mean of graded section scores (0-100), or null when
	nothing was AI-graded.
	"""

	__tablename__ = "qa_results"

	id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=_new_uuid)
	submission_id: Mapped[uuid.UUID] = mapped_column(
		Uuid, ForeignKey("submissions.id"), unique=True, nullable=False
	)
	overall_score: Mapped[int | None] = mapped_column(nullable=True)
	graded_section_count: Mapped[int] = mapped_column(default=0, nullable=False)
	sections: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
	graded_at: Mapped[datetime] = mapped_column(
		DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
	)
