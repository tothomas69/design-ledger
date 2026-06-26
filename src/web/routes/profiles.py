"""Profiles routes: list existing profiles and create new ones.

A profile names a set of section codes that start included when a submission is
created from it. The create form groups sections by template group, with the
required ones pre-checked.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.core import repository, schema
from src.web.deps import get_session, templates

router = APIRouter()


@router.get("/profiles", response_class=HTMLResponse)
def profiles_home(request: Request, session: Session = Depends(get_session)):
	"""List profiles and render the create form with grouped sections."""
	profiles = repository.list_profiles(session)
	profile_rows = [
		{
			"name": p.name,
			"description": p.description,
			"count": len(p.included_section_codes),
			"codes": ", ".join(sorted(p.included_section_codes)),
		}
		for p in profiles
	]

	groups = []
	for group in schema.Group:
		sections = []
		for section in schema.sections_in_group(group):
			sections.append(
				{
					"code": section.code,
					"name": section.name,
					"required": section.requirement is schema.Requirement.REQUIRED,
				}
			)
		groups.append(
			{
				"letter": group.value,
				"title": schema.GROUP_TITLES[group],
				"sections": sections,
			}
		)

	return templates.TemplateResponse(
		request,
		"profiles.html",
		{
			"active": "profiles",
			"profiles": profile_rows,
			"groups": groups,
		},
	)


@router.post("/profiles/create")
async def profiles_create(
	request: Request,
	session: Session = Depends(get_session),
):
	"""Create a profile from the submitted name and checked section codes."""
	form = await request.form()
	name = str(form.get("name", "")).strip()
	description = str(form.get("description", ""))
	codes = [str(value) for key, value in form.multi_items() if key == "codes"]

	if not name:
		return RedirectResponse("/profiles", status_code=303)

	repository.create_profile(session, name, included_section_codes=codes, description=description)
	session.commit()
	return RedirectResponse("/profiles", status_code=303)
