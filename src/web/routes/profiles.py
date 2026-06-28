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

from src.core import content, repository, schema
from src.web.deps import get_session, templates

router = APIRouter()

# Per-group accent colours, matching the intake form's group badges so the
# content editor reads as the same grouping the form uses.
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
def profiles_home(
	request: Request,
	tab: str = "profiles",
	session: Session = Depends(get_session),
):
	"""Render the Profiles page: a 'Create a profile' tab and a content tab.

	The `tab` query param selects which tab is active on load, so an action that
	redirects back (e.g. saving content) can return the user to the right tab.
	"""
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

	resolved = content.resolve_all(session)
	content_groups = []
	for group in schema.Group:
		rows = []
		for section in schema.sections_in_group(group):
			guidance = resolved[section.code]
			rows.append(
				{
					"code": section.code,
					"name": section.name,
					"purpose": guidance.purpose,
					"example": guidance.example,
					"purpose_is_default": guidance.purpose_is_default,
					"example_is_default": guidance.example_is_default,
					"edited": not (guidance.purpose_is_default and guidance.example_is_default),
				}
			)
		content_groups.append(
			{
				"letter": group.value,
				"title": schema.GROUP_TITLES[group],
				"accent": GROUP_ACCENT[group],
				"sections": rows,
			}
		)

	active_tab = "content" if tab == "content" else "profiles"

	return templates.TemplateResponse(
		request,
		"profiles.html",
		{
			"active": "profiles",
			"profiles": profile_rows,
			"groups": _grouped_sections(),
			"content_groups": content_groups,
			"active_tab": active_tab,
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


@router.get("/content/{code}/edit", response_class=HTMLResponse)
def content_edit(
	code: str,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Render the edit form for one section's purpose and example."""
	try:
		section = schema.get_section(code)
	except KeyError:
		return RedirectResponse("/profiles?tab=content", status_code=303)

	guidance = content.resolve_content(session, code)
	return templates.TemplateResponse(
		request,
		"content_edit.html",
		{
			"active": "profiles",
			"code": code,
			"name": section.name,
			"group_title": schema.GROUP_TITLES[section.group],
			"accent": GROUP_ACCENT[section.group],
			"purpose": guidance.purpose,
			"example": guidance.example,
			"rubric_text": "\n".join(guidance.rubric),
			"purpose_is_default": guidance.purpose_is_default,
			"example_is_default": guidance.example_is_default,
			"rubric_is_default": guidance.rubric_is_default,
			"default_purpose": section.purpose,
			"default_example": section.example,
		},
	)


@router.post("/content/{code}/edit")
async def content_save(
	code: str,
	request: Request,
	session: Session = Depends(get_session),
):
	"""Save purpose/example overrides for a section, then return to the content tab."""
	try:
		schema.get_section(code)
	except KeyError:
		return RedirectResponse("/profiles?tab=content", status_code=303)

	form = await request.form()
	purpose = str(form.get("purpose", ""))
	example = str(form.get("example", ""))
	rubric_raw = str(form.get("rubric", ""))
	# The rubric textarea is one point per line; split into a list (empty resets).
	rubric = [line for line in rubric_raw.splitlines()]
	content.set_override(session, code, purpose=purpose, example=example, rubric=rubric)
	session.commit()
	return RedirectResponse("/profiles?tab=content", status_code=303)


@router.post("/content/{code}/reset")
def content_reset(
	code: str,
	session: Session = Depends(get_session),
):
	"""Reset a section's guidance fully to its code defaults."""
	try:
		content.reset_section(session, code)
	except KeyError:
		return RedirectResponse("/profiles?tab=content", status_code=303)
	session.commit()
	return RedirectResponse("/profiles?tab=content", status_code=303)
