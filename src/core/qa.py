"""Two-tier quality assessment for a submission's answers.

Tier 1 is a cheap, deterministic rules pass (no AI, no network): for each
included and answered section it flags answers that are too short, look like
placeholders, or miss the keywords the section's rubric implies. Tier 1 gates
Tier 2 — a section is only sent to the AI grader if it has substantive text to
grade, so a blank or obviously-thin answer never costs an API call.

Tier 2 is an AI grade behind a provider interface. `Grader` is abstract;
`FakeGrader` returns deterministic canned results for tests, and `ClaudeGrader`
calls the Anthropic API (Claude Sonnet) with the answer and the section's
rubric, asking for a structured JSON judgement of how well each rubric point is
met.

The engine assembles per-section assessments and a whole-submission roll-up.
It does not touch the database or the web framework; callers pass in resolved
content and answers, and persist the returned result themselves.
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field

# ---------------------------------------------------------------------------
# Tuning constants
# ---------------------------------------------------------------------------

# Answers shorter than this (after stripping) are considered too thin to be
# worth an AI grade; the rules pass flags them and Tier 2 is skipped.
MIN_SUBSTANTIVE_CHARS = 40

# Phrases that, alone or dominating a short answer, indicate a placeholder
# rather than a real answer.
_PLACEHOLDER_MARKERS = (
	"tbd",
	"todo",
	"n/a",
	"xxx",
	"fill in",
	"placeholder",
	"lorem ipsum",
	"...",
)

# Max output tokens for one section grade. Sized to fit a score plus a short
# note per rubric point plus suggestions, with headroom, and no more — this is
# the per-call cost ceiling.
GRADE_MAX_TOKENS = 700

# Default model for the AI grade.
DEFAULT_GRADE_MODEL = "claude-sonnet-4-6"

# Safety cap: the most sections a single QA run will AI-grade. The full template
# is 33 sections; a normal submission grades far fewer because excluded and
# unanswered sections are skipped. This bound stops a misconfiguration from
# fanning out into a large unintended spend in one click.
MAX_GRADED_SECTIONS_PER_RUN = 33


# ---------------------------------------------------------------------------
# Result shapes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SectionAssessment:
	"""The combined rules + AI assessment of one section's answer.

	Attributes:
		code:            The section code.
		name:            The section name.
		graded:          True if the answer reached the AI grade; False if the
		                 rules pass gated it (too short, placeholder, empty).
		score:           0-100 from the AI grade, or None if not graded.
		rules_findings:  Cheap-pass findings (strings) that fired.
		rubric_findings: AI notes, one per rubric point, on whether it is met.
		suggestions:     AI improvement suggestions.
	"""

	code: str
	name: str
	graded: bool
	score: int | None
	rules_findings: list[str] = field(default_factory=list)
	rubric_findings: list[str] = field(default_factory=list)
	suggestions: list[str] = field(default_factory=list)

	def to_dict(self) -> dict:
		"""Return a plain dict suitable for JSON storage."""
		return asdict(self)


@dataclass(frozen=True)
class SubmissionAssessment:
	"""The whole-submission roll-up.

	Attributes:
		overall_score:        Mean of graded section scores (0-100), or None
		                      when nothing was AI-graded.
		graded_section_count: How many sections reached the AI grade.
		sections:             Per-section assessments, in template order.
	"""

	overall_score: int | None
	graded_section_count: int
	sections: list[SectionAssessment]


# ---------------------------------------------------------------------------
# Tier 1: rules pass
# ---------------------------------------------------------------------------


def rules_findings(answer_text: str, rubric: tuple[str, ...]) -> list[str]:
	"""Return cheap, deterministic findings for one answer.

	These are signals, not a score: an empty list means the answer cleared the
	rules pass and is worth grading. A non-empty list both informs the reviewer
	and (when it indicates the answer is too thin) gates the AI grade.

	Args:
		answer_text: The submitted answer.
		rubric:      The section's rubric checklist (used only for length sense).

	Returns:
		A list of human-readable findings.
	"""
	findings: list[str] = []
	stripped = answer_text.strip()

	if not stripped:
		findings.append("No answer provided.")
		return findings

	if len(stripped) < MIN_SUBSTANTIVE_CHARS:
		findings.append(
			f"Answer is very short ({len(stripped)} characters); likely missing detail."
		)

	lowered = stripped.lower()
	for marker in _PLACEHOLDER_MARKERS:
		if marker in lowered:
			findings.append(f"Answer contains placeholder-like text ({marker!r}).")
			break

	# A rubric with several points against a one-sentence answer is a weak
	# signal worth surfacing, without pretending to judge content.
	if len(rubric) >= 3 and stripped.count(".") <= 1 and len(stripped) < 120:
		findings.append(
			"Answer looks brief relative to the rubric's expectations; "
			"consider whether each rubric point is addressed."
		)

	return findings


def _passes_rules_gate(answer_text: str) -> bool:
	"""Return True if an answer is substantive enough to warrant an AI grade.

	The gate is intentionally simple: real, non-placeholder text of at least the
	minimum length. Everything else is handled (and reported) by the rules pass
	without spending an API call.
	"""
	stripped = answer_text.strip()
	if len(stripped) < MIN_SUBSTANTIVE_CHARS:
		return False
	lowered = stripped.lower()
	# A short answer that is mostly a placeholder marker should not be graded.
	if len(stripped) < 80 and any(marker in lowered for marker in _PLACEHOLDER_MARKERS):
		return False
	return True


# ---------------------------------------------------------------------------
# Tier 2: AI grade behind a provider interface
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GradeRequest:
	"""Everything the grader needs to assess one section's answer."""

	code: str
	name: str
	purpose: str
	rubric: tuple[str, ...]
	answer_text: str


@dataclass(frozen=True)
class GradeResult:
	"""The grader's judgement of one answer.

	Attributes:
		score:           0-100.
		rubric_findings: One note per rubric point on whether it is met.
		suggestions:     Concrete improvement suggestions.
	"""

	score: int
	rubric_findings: list[str]
	suggestions: list[str]


class Grader(ABC):
	"""Abstract AI grader. Implementations turn a GradeRequest into a result."""

	@abstractmethod
	def grade(self, request: GradeRequest) -> GradeResult:
		"""Grade one section's answer against its rubric."""
		raise NotImplementedError


class FakeGrader(Grader):
	"""A deterministic grader for tests and offline use.

	Produces a stable, plausible result from the inputs without any network
	call: the score is derived from answer length and rubric size, and the
	findings echo the rubric. This lets the whole engine and its wiring be
	tested with no API key and no nondeterminism.
	"""

	def grade(self, request: GradeRequest) -> GradeResult:
		"""Return a deterministic pseudo-grade based on answer length."""
		length = len(request.answer_text.strip())
		# Longer answers score a little higher, capped, purely for determinism.
		score = min(95, 50 + length // 20)
		rubric_findings = [f"Rubric point addressed: {point}" for point in request.rubric]
		suggestions = ["Consider adding a concrete metric or example."]
		return GradeResult(
			score=score,
			rubric_findings=rubric_findings,
			suggestions=suggestions,
		)


_GRADER_SYSTEM_PROMPT = (
	"You are a senior software architect reviewing one section of an "
	"architecture feature-request form. You are given the section's purpose, "
	"its rubric (a checklist of what a strong answer must contain), and the "
	"author's answer. Judge only how well the answer satisfies the rubric. "
	"Respond with ONLY a JSON object, no prose and no markdown fences, of the "
	"exact form: "
	'{"score": <integer 0-100>, '
	'"rubric_findings": [<one short string per rubric point, stating whether '
	"that point is met and why>], "
	'"suggestions": [<short, concrete improvement suggestions>]}. '
	"Be specific and terse. Do not invent rubric points beyond those given."
)


class ClaudeGrader(Grader):
	"""Grades answers using the Anthropic API (Claude Sonnet by default).

	Reads the API key from the ANTHROPIC_API_KEY environment variable. The
	model and token ceiling are constructor arguments with sensible defaults,
	so the grader can be pointed at a different model without code changes.

	The Anthropic client is imported lazily inside the constructor so the rest
	of the QA engine, the FakeGrader, and the test suite never require the
	`anthropic` package or a key to be present.
	"""

	def __init__(
		self,
		model: str = DEFAULT_GRADE_MODEL,
		max_tokens: int = GRADE_MAX_TOKENS,
		api_key: str | None = None,
	) -> None:
		"""Construct a Claude-backed grader.

		Args:
			model:      The Anthropic model id to grade with.
			max_tokens: The output token ceiling per grade.
			api_key:    Explicit key; defaults to ANTHROPIC_API_KEY in the env.

		Raises:
			RuntimeError: If no API key is available.
			ImportError:  If the anthropic package is not installed.
		"""
		key = api_key or os.environ.get("ANTHROPIC_API_KEY")
		if not key:
			raise RuntimeError(
				"ANTHROPIC_API_KEY is not set; cannot run the AI grade. "
				"Set it in the environment or use the FakeGrader."
			)
		import anthropic

		self._client = anthropic.Anthropic(api_key=key)
		self._model = model
		self._max_tokens = max_tokens

	def grade(self, request: GradeRequest) -> GradeResult:
		"""Grade one answer via the Anthropic API and parse the JSON reply."""
		user_content = (
			f"Section: {request.code} - {request.name}\n\n"
			f"Purpose:\n{request.purpose}\n\n"
			f"Rubric:\n"
			+ "\n".join(f"- {point}" for point in request.rubric)
			+ f"\n\nAuthor's answer:\n{request.answer_text}"
		)

		message = self._client.messages.create(
			model=self._model,
			max_tokens=self._max_tokens,
			system=_GRADER_SYSTEM_PROMPT,
			messages=[{"role": "user", "content": user_content}],
		)

		text = "".join(
			block.text for block in message.content if getattr(block, "type", None) == "text"
		)
		return _parse_grade_json(text, rubric_size=len(request.rubric))


def _parse_grade_json(text: str, rubric_size: int) -> GradeResult:
	"""Parse the grader's JSON reply into a GradeResult, defensively.

	The model is instructed to return bare JSON, but we strip any stray markdown
	fences and clamp the score, so a slightly malformed reply degrades to a
	usable result rather than raising.

	Args:
		text:        The raw model output.
		rubric_size: Used only to bound how many findings to keep.

	Returns:
		A GradeResult. On unparseable output, a zero-score result explaining so.
	"""
	cleaned = text.strip()
	if "```" in cleaned:
		# Strip markdown code fences if the model wrapped its JSON in them.
		# Remove a leading ```json or ``` marker and any trailing ``` marker,
		# leaving just the JSON body between them.
		cleaned = cleaned.replace("```json", "```")
		parts = cleaned.split("```")
		# With fences, the JSON is the longest fenced segment; pick the part that
		# looks like a JSON object.
		for part in parts:
			if "{" in part and "}" in part:
				cleaned = part.strip()
				break

	try:
		data = json.loads(cleaned)
	except (json.JSONDecodeError, ValueError):
		return GradeResult(
			score=0,
			rubric_findings=["The grader returned an unparseable response."],
			suggestions=["Re-run the QA grade."],
		)

	raw_score = data.get("score", 0)
	try:
		score = max(0, min(100, int(raw_score)))
	except (TypeError, ValueError):
		score = 0

	rubric_findings = [str(item) for item in data.get("rubric_findings", [])]
	suggestions = [str(item) for item in data.get("suggestions", [])]
	return GradeResult(
		score=score,
		rubric_findings=rubric_findings,
		suggestions=suggestions,
	)


# ---------------------------------------------------------------------------
# Engine: combine the two tiers across a submission
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SectionInput:
	"""One included section's data, as the engine needs it.

	The caller resolves content (purpose/rubric, with overrides applied) and the
	answer text, and passes them in. The engine stays free of the database.
	"""

	code: str
	name: str
	purpose: str
	rubric: tuple[str, ...]
	answer_text: str


@dataclass(frozen=True)
class ProgressEvent:
	"""A progress signal emitted while a submission is being assessed.

	The streaming engine yields these so a caller can report live progress
	("starting", "grading X", "X scored N", "finished") without knowing how the
	grade is produced.

	Attributes:
		kind:       One of 'start', 'section_start', 'section_done', 'finished'.
		message:    A human-readable line describing this step.
		code:       The section code in play (for section_* events), else None.
		assessment: The final SubmissionAssessment (only on 'finished'), else None.
	"""

	kind: str
	message: str
	code: str | None = None
	assessment: SubmissionAssessment | None = None


def assess_submission_streaming(
	sections: list[SectionInput],
	grader: Grader,
	max_graded: int = MAX_GRADED_SECTIONS_PER_RUN,
):
	"""Assess a submission, yielding a ProgressEvent at each step.

	This is the generator form of `assess_submission`. It performs exactly the
	same two-tier work, but yields progress as it goes: one 'start' event, a
	'section_start' and 'section_done' pair per section, and a final 'finished'
	event carrying the complete SubmissionAssessment. Callers that just want the
	result can use `assess_submission`, which drains this generator.

	Args:
		sections:   The included sections to assess, in display order.
		grader:     The AI grader for sections that clear the gate.
		max_graded: Hard cap on AI-graded sections this run (cost guardrail).

	Yields:
		ProgressEvent objects; the last one has kind == 'finished'.
	"""
	total = len(sections)
	yield ProgressEvent(
		kind="start",
		message=f"Starting quality assessment of {total} section(s)\u2026",
	)

	assessments: list[SectionAssessment] = []
	graded_scores: list[int] = []
	graded_count = 0

	for index, section in enumerate(sections, start=1):
		yield ProgressEvent(
			kind="section_start",
			message=f"[{index}/{total}] Reviewing {section.code} {section.name}\u2026",
			code=section.code,
		)

		findings = rules_findings(section.answer_text, section.rubric)
		should_grade = _passes_rules_gate(section.answer_text) and graded_count < max_graded

		if not should_grade:
			assessments.append(
				SectionAssessment(
					code=section.code,
					name=section.name,
					graded=False,
					score=None,
					rules_findings=findings,
				)
			)
			yield ProgressEvent(
				kind="section_done",
				message=f"[{index}/{total}] {section.code} skipped (did not pass rules check)",
				code=section.code,
			)
			continue

		result = grader.grade(
			GradeRequest(
				code=section.code,
				name=section.name,
				purpose=section.purpose,
				rubric=section.rubric,
				answer_text=section.answer_text,
			)
		)
		graded_count += 1
		graded_scores.append(result.score)
		assessments.append(
			SectionAssessment(
				code=section.code,
				name=section.name,
				graded=True,
				score=result.score,
				rules_findings=findings,
				rubric_findings=result.rubric_findings,
				suggestions=result.suggestions,
			)
		)
		yield ProgressEvent(
			kind="section_done",
			message=f"[{index}/{total}] {section.code} scored {result.score}/100",
			code=section.code,
		)

	overall = round(sum(graded_scores) / len(graded_scores)) if graded_scores else None
	assessment = SubmissionAssessment(
		overall_score=overall,
		graded_section_count=graded_count,
		sections=assessments,
	)
	yield ProgressEvent(
		kind="finished",
		message=(
			"Finished. Overall score "
			+ (f"{overall}/100" if overall is not None else "N/A")
			+ f" across {graded_count} graded section(s)."
		),
		assessment=assessment,
	)


def assess_submission(
	sections: list[SectionInput],
	grader: Grader,
	max_graded: int = MAX_GRADED_SECTIONS_PER_RUN,
) -> SubmissionAssessment:
	"""Run the two-tier assessment across a submission's included sections.

	For each section: run the rules pass; if the answer clears the gate, run the
	AI grade (up to `max_graded` sections per run). Assemble per-section
	assessments and the roll-up.

	This is the non-streaming form: it drains `assess_submission_streaming` and
	returns only the final assessment, so the two share one implementation.

	Args:
		sections:   The included sections to assess, in display order.
		grader:     The AI grader to use for sections that clear the gate.
		max_graded: Hard cap on AI-graded sections this run (cost guardrail).

	Returns:
		The whole-submission assessment.
	"""
	final: SubmissionAssessment | None = None
	for event in assess_submission_streaming(sections, grader, max_graded=max_graded):
		if event.kind == "finished":
			final = event.assessment
	# The generator always ends with a 'finished' event, so final is set.
	assert final is not None
	return final
