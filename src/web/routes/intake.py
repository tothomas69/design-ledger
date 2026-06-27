"""Intake routes: create a submission, render the grouped editor, save edits.

Answers and inclusion auto-save via HTMX posts (the textarea posts on change,
the toggle posts on change). Status and priority save via an explicit form
post. Each save returns a small HTML fragment that HTMX swaps in place.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.core import content, repository, schema
from src.core.models import (
	GOVERNANCE_FLAG_LABELS,
	GovernanceFlag,
	Priority,
	Profile,
	SubmissionStatus,
)
from src.web.deps import get_session, templates

router = APIRouter()

GROUP_ACCENT: dict[schema.Group, str] = {
	schema.Group.FEATURE_BUSINESS: "#0891b2",
	schema.Group.TECHNICAL: "#7c3aed",
	schema.Group.NON_FUNCTIONAL: "#059669",
	schema.Group.DELIVERY: "#dc2626",
	schema.Group.RESOURCE_COST: "#d97706",
	schema.Group.RESOLUTION: "#64748b",
	schema.Group.GOVERNANCE: "#0f2342",
	schema.Group.AGENTIC: "#0d766e",
}

_REQUIREMENT_CLASS: dict[schema.Requirement, str] = {
	schema.Requirement.REQUIRED: "badge-required",
	schema.Requirement.CONDITIONAL: "badge-conditional",
	schema.Requirement.OPTIONAL: "badge-optional",
}


def _editor_context(session: Session, submission_id: uuid.UUID) -> dict:
	"""Assemble the template context for the grouped editor view.

	Returns an empty dict if the submission does not exist, so the caller can
	redirect rather than render. The request object is not included here; the
	route passes it to TemplateResponse positionally.
	"""
	submission = repository.get_submission(session, submission_id)
	if submission is None:
		return {}
	answers = repository.get_answers(session, submission_id)
	completion = repository.group_completion(session, submission_id)
	resolved = content.resolve_all(session)

	groups = []
	for group in schema.Group:
		stats = completion[group]
		sections = []
		for section in schema.sections_in_group(group):
			answer = answers.get(section.code)
			guidance = resolved[section.code]
			sections.append(
				{
					"code": section.code,
					"name": section.name,
					"purpose": guidance.purpose,
					"example": guidance.example,
					"requirement_class": _REQUIREMENT_CLASS[section.requirement],
					"requirement_label": section.requirement.value,
					"is_included": answer.is_included if answer else False,
					"answer_text": answer.answer_text if answer else "",
				}
			)
		groups.append(
			{
				"letter": group.value,
				"title": schema.GROUP_TITLES[group],
				"desc": schema.GROUP_DESCRIPTIONS[group],
				"accent": GROUP_ACCENT[group],
				"percent": stats.percent,
				"answered": stats.answered,
				"included": stats.included,
				"sections": sections,
			}
		)

	return {
		"active": "intake",
		"submission": submission,
		"groups": groups,
		"statuses": list(SubmissionStatus),
		"priorities": [None, *list(Priority)],
		"governance_flags": [
			{
				"value": flag.value,
				"label": GOVERNANCE_FLAG_LABELS[flag],
				"active": flag.value in submission.governance_flags,
			}
			for flag in GovernanceFlag
		],
		"created_date": submission.created_at.strftime("%Y-%m-%d"),
	}


@router.get("/intake", response_class=HTMLResponse)
def intake_home(request: Request, session: Session = Depends(get_session)):
	"""Show the create form plus a list of existing submissions to resume."""
	submissions = repository.list_submissions(session)
	profiles = repository.list_profiles(session)
	return templates.TemplateResponse(
		request,
		"intake_start.html",
		{
			"active": "intake",
			"submissions": submissions,
			"profiles": profiles,
		},
	)


@router.post("/intake/create")
def intake_create(
	feature_name: str = Form(...),
	submitted_by: str = Form(""),
	profile_id: str = Form(""),
	session: Session = Depends(get_session),
):
	"""Create a submission and redirect to its editor."""
	profile = None
	if profile_id:
		profile = session.get(Profile, uuid.UUID(profile_id))
	submission = repository.create_submission(
		session, feature_name, submitted_by=submitted_by, profile=profile
	)
	session.commit()
	return RedirectResponse(f"/intake/{submission.id}", status_code=303)


@router.get("/intake/{submission_id}", response_class=HTMLResponse)
def intake_editor(
	submission_id: uuid.UUID,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Render the grouped editor for a submission."""
	context = _editor_context(session, submission_id)
	if not context:
		return RedirectResponse("/intake", status_code=303)
	return templates.TemplateResponse(request, "intake_editor.html", context)


@router.post("/intake/{submission_id}/answer/{code}", response_class=HTMLResponse)
def save_answer(
	submission_id: uuid.UUID,
	code: str,
	answer_text: str = Form(""),
	session: Session = Depends(get_session),
):
	"""Persist an answer and return a small 'saved' confirmation fragment."""
	repository.set_answer(session, submission_id, code, answer_text)
	return HTMLResponse('<span class="save-hint saved">&check; saved</span>')


@router.post("/intake/{submission_id}/include/{code}", response_class=HTMLResponse)
def save_inclusion(
	submission_id: uuid.UUID,
	code: str,
	request: Request,
	included: str = Form(""),
	session: Session = Depends(get_session),
):
	"""Toggle inclusion and re-render the whole editor so percents update."""
	repository.set_inclusion(session, submission_id, code, included == "on")
	session.commit()
	context = _editor_context(session, submission_id)
	return templates.TemplateResponse(request, "intake_editor.html", context)


@router.post("/intake/{submission_id}/meta")
def save_meta(
	submission_id: uuid.UUID,
	status: str = Form(...),
	priority: str = Form(""),
	session: Session = Depends(get_session),
):
	"""Save status and priority, then redirect back to the editor."""
	repository.set_status(session, submission_id, SubmissionStatus(status))
	new_priority = Priority(priority) if priority else None
	repository.set_priority(session, submission_id, new_priority)
	session.commit()
	return RedirectResponse(f"/intake/{submission_id}", status_code=303)


@router.post("/intake/{submission_id}/status/{value}", response_class=HTMLResponse)
def set_status_chip(
	submission_id: uuid.UUID,
	value: str,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Set status from a chip click and re-render the meta block."""
	repository.set_status(session, submission_id, SubmissionStatus(value))
	session.commit()
	context = _editor_context(session, submission_id)
	return templates.TemplateResponse(request, "_meta_block.html", context)


@router.post("/intake/{submission_id}/priority/{value}", response_class=HTMLResponse)
def set_priority_chip(
	submission_id: uuid.UUID,
	value: str,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Set priority from a chip click and re-render the meta block.

	A value of 'none' clears the priority.
	"""
	new_priority = None if value == "none" else Priority(value)
	repository.set_priority(session, submission_id, new_priority)
	session.commit()
	context = _editor_context(session, submission_id)
	return templates.TemplateResponse(request, "_meta_block.html", context)


@router.post("/intake/{submission_id}/govflag/{value}", response_class=HTMLResponse)
def toggle_governance_flag(
	submission_id: uuid.UUID,
	value: str,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Toggle one governance flag on/off and re-render the meta block."""
	submission = repository.get_submission(session, submission_id)
	if submission is None:
		return RedirectResponse("/intake", status_code=303)
	current = set(submission.governance_flags)
	if value in current:
		current.discard(value)
	else:
		current.add(value)
	repository.set_governance_flags(session, submission_id, sorted(current))
	session.commit()
	context = _editor_context(session, submission_id)
	return templates.TemplateResponse(request, "_meta_block.html", context)


@router.post("/intake/{submission_id}/metadata")
def save_submission_metadata(
	submission_id: uuid.UUID,
	submitted_by: str = Form(""),
	version: str = Form("1.0"),
	session: Session = Depends(get_session),
):
	"""Save submitted-by and version, then redirect back to the editor."""
	repository.update_metadata(session, submission_id, submitted_by, version)
	session.commit()
	return RedirectResponse(f"/intake/{submission_id}", status_code=303)
