"""Profiles routes: list existing profiles and create new ones.

A profile names a set of section codes that start included when a submission is
created from it. The create form groups sections by template group, with the
required ones pre-checked.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.core import repository, schema
from src.web.deps import get_session, templates

router = APIRouter()


def _grouped_sections(included_codes: set[str] | None = None) -> list[dict]:
	"""Build the grouped-section structure for the create/edit forms.

	When included_codes is given, each section is marked checked if its code is
	in that set (edit mode). When None, required sections are checked by default
	(create mode).

	Args:
		included_codes: The codes to mark checked, or None for required-default.

	Returns:
		A list of group dicts, each with its sections and their checked state.
	"""
	groups = []
	for group in schema.Group:
		sections = []
		for section in schema.sections_in_group(group):
			is_required = section.requirement is schema.Requirement.REQUIRED
			if included_codes is None:
				checked = is_required
			else:
				checked = section.code in included_codes
			sections.append(
				{
					"code": section.code,
					"name": section.name,
					"checked": checked,
				}
			)
		groups.append(
			{
				"letter": group.value,
				"title": schema.GROUP_TITLES[group],
				"sections": sections,
			}
		)
	return groups


@router.get("/profiles", response_class=HTMLResponse)
def profiles_home(request: Request, session: Session = Depends(get_session)):
	"""List profiles and render the create form with grouped sections."""
	profiles = repository.list_profiles(session)
	profile_rows = [
		{
			"id": p.id,
			"name": p.name,
			"description": p.description,
			"count": len(p.included_section_codes),
			"codes": ", ".join(sorted(p.included_section_codes)),
		}
		for p in profiles
	]

	return templates.TemplateResponse(
		request,
		"profiles.html",
		{
			"active": "profiles",
			"profiles": profile_rows,
			"groups": _grouped_sections(),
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


@router.get("/profiles/{profile_id}/edit", response_class=HTMLResponse)
def profiles_edit(
	profile_id: uuid.UUID,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Render the edit form for one profile, pre-filled with its current values."""
	profile = repository.get_profile(session, profile_id)
	if profile is None:
		return RedirectResponse("/profiles", status_code=303)

	return templates.TemplateResponse(
		request,
		"profile_edit.html",
		{
			"active": "profiles",
			"profile": profile,
			"groups": _grouped_sections(set(profile.included_section_codes)),
		},
	)


@router.post("/profiles/{profile_id}/edit")
async def profiles_update(
	profile_id: uuid.UUID,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Apply an edit to an existing profile, then return to the list."""
	form = await request.form()
	name = str(form.get("name", "")).strip()
	description = str(form.get("description", ""))
	codes = [str(value) for key, value in form.multi_items() if key == "codes"]

	if not name:
		return RedirectResponse(f"/profiles/{profile_id}/edit", status_code=303)

	repository.update_profile(
		session, profile_id, name, included_section_codes=codes, description=description
	)
	session.commit()
	return RedirectResponse("/profiles", status_code=303)
