"""Tests for the two-tier QA engine: rules pass, gate, grader, roll-up."""

from src.core import qa


def _section(code="A1", answer="x", rubric=("point one",)):
	"""Build a SectionInput with sensible defaults for tests."""
	return qa.SectionInput(
		code=code,
		name="Test Section",
		purpose="Why this matters.",
		rubric=rubric,
		answer_text=answer,
	)


# ---------------------------------------------------------------------------
# Tier 1: rules pass
# ---------------------------------------------------------------------------


def test_rules_flags_empty_answer():
	"""An empty answer is reported as missing."""
	findings = qa.rules_findings("   ", ("a",))
	assert any("No answer" in f for f in findings)


def test_rules_flags_short_answer():
	"""A very short answer is flagged as likely missing detail."""
	findings = qa.rules_findings("too short", ("a",))
	assert any("very short" in f for f in findings)


def test_rules_flags_placeholder():
	"""Placeholder-like text is detected."""
	findings = qa.rules_findings("This is a TBD for now and will be filled later", ("a",))
	assert any("placeholder" in f for f in findings)


def test_rules_clean_answer_has_no_findings():
	"""A substantive answer with no placeholder text clears the rules pass."""
	answer = (
		"This feature integrates a scoring layer that ranks alerts by severity, "
		"running locally to preserve data sovereignty across all tenants."
	)
	findings = qa.rules_findings(answer, ("point one", "point two"))
	assert findings == []


# ---------------------------------------------------------------------------
# Tier 2: FakeGrader and the gate
# ---------------------------------------------------------------------------


def test_fake_grader_is_deterministic():
	"""The FakeGrader returns the same score for the same input."""
	grader = qa.FakeGrader()
	request = qa.GradeRequest(
		code="A1",
		name="N",
		purpose="P",
		rubric=("one", "two"),
		answer_text="a fairly substantial answer that exceeds the minimum length easily",
	)
	first = grader.grade(request)
	second = grader.grade(request)
	assert first.score == second.score
	assert len(first.rubric_findings) == 2


def test_gate_skips_thin_answers():
	"""A submission of only thin answers grades nothing but still reports rules."""
	sections = [_section(answer="TBD"), _section(code="A2", answer="short")]
	assessment = qa.assess_submission(sections, qa.FakeGrader())
	assert assessment.graded_section_count == 0
	assert assessment.overall_score is None
	# Every section still appears, with rules findings.
	assert len(assessment.sections) == 2
	assert all(not s.graded for s in assessment.sections)


def test_substantive_answer_is_graded():
	"""A substantive answer clears the gate and is AI-graded."""
	answer = (
		"This feature integrates an ML scoring layer that ranks security alerts "
		"by predicted severity, running locally to preserve data sovereignty."
	)
	sections = [_section(answer=answer)]
	assessment = qa.assess_submission(sections, qa.FakeGrader())
	assert assessment.graded_section_count == 1
	assert assessment.overall_score is not None
	assert assessment.sections[0].graded


def test_rollup_is_mean_of_graded_scores():
	"""The roll-up is the rounded mean of graded section scores."""
	long_answer = "word " * 40  # comfortably over the gate threshold
	sections = [_section(answer=long_answer), _section(code="A2", answer=long_answer)]
	assessment = qa.assess_submission(sections, qa.FakeGrader())
	graded = [s.score for s in assessment.sections if s.graded]
	expected = round(sum(graded) / len(graded))
	assert assessment.overall_score == expected


def test_max_graded_cap_is_respected():
	"""The per-run cap limits how many sections are AI-graded."""
	long_answer = "word " * 40
	sections = [_section(code=f"A{i}", answer=long_answer) for i in range(1, 6)]
	assessment = qa.assess_submission(sections, qa.FakeGrader(), max_graded=2)
	assert assessment.graded_section_count == 2


# ---------------------------------------------------------------------------
# JSON parsing
# ---------------------------------------------------------------------------


def test_parse_grade_json_handles_clean_json():
	"""A well-formed JSON reply parses into a GradeResult."""
	text = '{"score": 82, "rubric_findings": ["met"], "suggestions": ["add a metric"]}'
	result = qa._parse_grade_json(text, rubric_size=1)
	assert result.score == 82
	assert result.rubric_findings == ["met"]
	assert result.suggestions == ["add a metric"]


def test_parse_grade_json_strips_markdown_fences():
	"""A reply wrapped in markdown fences still parses."""
	text = '```json\n{"score": 70, "rubric_findings": [], "suggestions": []}\n```'
	result = qa._parse_grade_json(text, rubric_size=1)
	assert result.score == 70


def test_parse_grade_json_clamps_score():
	"""An out-of-range score is clamped to 0-100."""
	text = '{"score": 250, "rubric_findings": [], "suggestions": []}'
	result = qa._parse_grade_json(text, rubric_size=1)
	assert result.score == 100


def test_parse_grade_json_degrades_on_garbage():
	"""Unparseable output yields a zero-score result rather than raising."""
	result = qa._parse_grade_json("not json at all", rubric_size=1)
	assert result.score == 0
	assert result.rubric_findings


def test_section_assessment_to_dict_roundtrips():
	"""SectionAssessment.to_dict produces JSON-serialisable keys."""
	long_answer = "word " * 40
	assessment = qa.assess_submission([_section(answer=long_answer)], qa.FakeGrader())
	as_dict = assessment.sections[0].to_dict()
	assert set(as_dict.keys()) == {
		"code",
		"name",
		"graded",
		"score",
		"rules_findings",
		"rubric_findings",
		"suggestions",
	}


# ---------------------------------------------------------------------------
# Streaming
# ---------------------------------------------------------------------------


def test_streaming_emits_start_and_finished():
	"""The streaming generator brackets the run with start and finished events."""
	long_answer = "word " * 40
	events = list(qa.assess_submission_streaming([_section(answer=long_answer)], qa.FakeGrader()))
	assert events[0].kind == "start"
	assert events[-1].kind == "finished"
	# The final event carries the full assessment.
	assert events[-1].assessment is not None
	assert events[-1].assessment.graded_section_count == 1


def test_streaming_emits_per_section_events():
	"""Each section yields a start and a done event, in order."""
	long_answer = "word " * 40
	sections = [_section(code="A1", answer=long_answer), _section(code="A2", answer=long_answer)]
	events = list(qa.assess_submission_streaming(sections, qa.FakeGrader()))

	starts = [e for e in events if e.kind == "section_start"]
	dones = [e for e in events if e.kind == "section_done"]
	assert [e.code for e in starts] == ["A1", "A2"]
	assert [e.code for e in dones] == ["A1", "A2"]


def test_streaming_and_batch_agree():
	"""The streamed final assessment matches the non-streaming result."""
	long_answer = "word " * 40
	sections = [_section(answer=long_answer)]

	batch = qa.assess_submission(sections, qa.FakeGrader())
	streamed = [
		e.assessment
		for e in qa.assess_submission_streaming(sections, qa.FakeGrader())
		if e.kind == "finished"
	][0]

	assert batch.overall_score == streamed.overall_score
	assert batch.graded_section_count == streamed.graded_section_count
	assert len(batch.sections) == len(streamed.sections)


def test_streaming_done_message_includes_score():
	"""A graded section's done event mentions its score."""
	long_answer = "word " * 40
	events = list(qa.assess_submission_streaming([_section(answer=long_answer)], qa.FakeGrader()))
	done = next(e for e in events if e.kind == "section_done")
	assert "scored" in done.message
