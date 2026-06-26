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

from src.core import repository, schema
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


@router.get("/admin/{submission_id}", response_class=HTMLResponse)
def admin_detail(
	submission_id: uuid.UUID,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Show one submission's completion and answers."""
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
		},
	)


@router.post("/admin/{submission_id}/archive")
def admin_archive(
	submission_id: uuid.UUID,
	session: Session = Depends(get_session),
):
	"""Archive a submission and return to the list."""
	repository.set_status(session, submission_id, SubmissionStatus.ARCHIVED)
	session.commit()
	return RedirectResponse("/admin", status_code=303)
