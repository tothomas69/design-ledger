"""Admin routes: list submissions, view one in detail, archive.

Lists submissions newest-first (archived hidden unless requested). The detail
view shows completion per group and the answers, with status chips and an
archive action.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.core import content, qa, repository, schema
from src.core.models import SubmissionStatus
from src.web.deps import get_session, templates

router = APIRouter()


@router.get("/admin", response_class=HTMLResponse)
def admin_list(
	request: Request,
	include_archived: bool = False,
	session: Session = Depends(get_session),
):
	"""List submissions for review and management."""
	submissions = repository.list_submissions(session, include_archived=include_archived)
	rows = [
		{
			"id": s.id,
			"feature_name": s.feature_name,
			"status_label": s.status.value.replace("_", " ").title(),
			"status_value": s.status.value,
			"priority_label": s.priority.value.title() if s.priority else "\u2014",
			"submitted_by": s.submitted_by or "\u2014",
		}
		for s in submissions
	]
	return templates.TemplateResponse(
		request,
		"admin_list.html",
		{
			"active": "admin",
			"rows": rows,
			"include_archived": include_archived,
		},
	)


def _qa_context(session: Session, submission_id: uuid.UUID) -> dict | None:
	"""Return the stored QA result for the detail template, or None if never run.

	Shapes the persisted JSON into a small dict the template renders directly:
	the roll-up score, how many sections were graded, when it ran, and the
	per-section audit rows. Each audit row is joined to the answer text it
	reviewed, so the template can render the AI analysis beside the answer.
	"""
	stored = repository.get_qa_result(session, submission_id)
	if stored is None:
		return None

	# Map section code -> the answer text that was graded and the section's
	# purpose (the question prompt), so the results view can show the question,
	# the editable answer, and the AI's analysis side by side.
	answers = repository.get_answers(session, submission_id)
	resolved = content.resolve_all(session)
	sections = []
	for entry in stored.sections:
		code = entry.get("code")
		answer = answers.get(code)
		guidance = resolved.get(code)
		sections.append(
			{
				**entry,
				"answer_text": answer.answer_text.strip() if answer else "",
				"purpose": guidance.purpose if guidance else "",
			}
		)

	return {
		"overall_score": stored.overall_score,
		"graded_section_count": stored.graded_section_count,
		"graded_at": stored.graded_at.strftime("%Y-%m-%d %H:%M UTC"),
		"sections": sections,
	}


@router.get("/admin/{submission_id}", response_class=HTMLResponse)
def admin_detail(
	submission_id: uuid.UUID,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Show one submission's completion and answers, plus any stored QA result."""
	submission = repository.get_submission(session, submission_id)
	if submission is None:
		return RedirectResponse("/admin", status_code=303)
	answers = repository.get_answers(session, submission_id)
	completion = repository.group_completion(session, submission_id)

	groups = []
	for group in schema.Group:
		stats = completion[group]
		sections = []
		for section in schema.sections_in_group(group):
			answer = answers.get(section.code)
			if answer is None or not answer.is_included:
				continue
			sections.append(
				{
					"code": section.code,
					"name": section.name,
					"answer_text": answer.answer_text.strip(),
				}
			)
		groups.append(
			{
				"letter": group.value,
				"title": schema.GROUP_TITLES[group],
				"percent": stats.percent,
				"answered": stats.answered,
				"included": stats.included,
				"sections": sections,
			}
		)

	return templates.TemplateResponse(
		request,
		"admin_detail.html",
		{
			"active": "admin",
			"submission": submission,
			"groups": groups,
			"qa": _qa_context(session, submission_id),
		},
	)


def _build_qa_inputs(session: Session, submission_id: uuid.UUID) -> list[qa.SectionInput]:
	"""Assemble the included, answered sections as QA engine inputs.

	Only included sections with non-empty answer text are sent to the engine;
	everything else is neither graded nor counted. Guidance (purpose/rubric) is
	read through the content resolver so any overrides are respected.
	"""
	answers = repository.get_answers(session, submission_id)
	resolved = content.resolve_all(session)

	inputs: list[qa.SectionInput] = []
	for section in schema.SECTIONS:
		answer = answers.get(section.code)
		if answer is None or not answer.is_included:
			continue
		if not answer.answer_text.strip():
			continue
		guidance = resolved[section.code]
		inputs.append(
			qa.SectionInput(
				code=section.code,
				name=section.name,
				purpose=guidance.purpose,
				rubric=guidance.rubric,
				answer_text=answer.answer_text,
			)
		)
	return inputs


@router.post("/admin/{submission_id}/qa")
def admin_run_qa(
	submission_id: uuid.UUID,
	session: Session = Depends(get_session),
):
	"""Run the two-tier QA assessment and store the most recent result.

	Builds the included, answered sections into engine inputs, grades them with
	the Claude-backed grader (behind the rules gate), persists the result, and
	returns to the detail page where it is displayed.
	"""
	submission = repository.get_submission(session, submission_id)
	if submission is None:
		return RedirectResponse("/admin", status_code=303)

	inputs = _build_qa_inputs(session, submission_id)
	grader = qa.ClaudeGrader()
	assessment = qa.assess_submission(inputs, grader)
	repository.save_qa_result(session, submission_id, assessment)
	session.commit()
	return RedirectResponse(f"/admin/{submission_id}", status_code=303)


@router.post("/admin/{submission_id}/archive")
def admin_archive(
	submission_id: uuid.UUID,
	session: Session = Depends(get_session),
):
	"""Archive a submission and return to the list."""
	repository.set_status(session, submission_id, SubmissionStatus.ARCHIVED)
	session.commit()
	return RedirectResponse("/admin", status_code=303)
