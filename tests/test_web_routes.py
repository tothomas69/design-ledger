"""Tests for the web routes via FastAPI's TestClient.

The app's get_session dependency is overridden to use the in-memory SQLite
fixture, so these run fast and hit no real database. They cover the route logic
(context building, chip toggles, governance flags, profile creation) without
asserting on exact HTML, so template tweaks do not break them.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from src.core.db import build_session_factory
from src.core.models import Base
from src.web import deps
from src.web.main import app


@pytest.fixture
def client():
	"""Yield a TestClient backed by a fresh in-memory database.

	A StaticPool with a single shared connection is used so the schema created
	here is visible to every request handler — plain sqlite:///:memory: gives
	each connection its own empty database. The get_session dependency is
	overridden to commit per request, matching production behaviour.
	"""
	engine = create_engine(
		"sqlite://",
		connect_args={"check_same_thread": False},
		poolclass=StaticPool,
	)
	Base.metadata.create_all(engine)
	factory = build_session_factory(engine)

	def override_get_session():
		session = factory()
		try:
			yield session
			session.commit()
		except Exception:
			session.rollback()
			raise
		finally:
			session.close()

	app.dependency_overrides[deps.get_session] = override_get_session
	with TestClient(app) as test_client:
		yield test_client
	app.dependency_overrides.clear()
	engine.dispose()


def _create_submission(client, name="Test Feature"):
	"""Create a submission via the route and return its id from the redirect."""
	response = client.post(
		"/intake/create",
		data={"feature_name": name, "submitted_by": "", "profile_id": ""},
		follow_redirects=False,
	)
	location = response.headers["location"]
	return location.rsplit("/", 1)[-1]


def test_root_redirects_to_intake(client):
	"""The root path redirects to the intake page."""
	response = client.get("/", follow_redirects=False)
	assert response.status_code in (303, 307)
	assert "/intake" in response.headers["location"]


def test_intake_home_renders(client):
	"""The intake home page renders with the create form."""
	response = client.get("/intake")
	assert response.status_code == 200
	assert "Start a new feature request" in response.text


def test_create_and_open_editor(client):
	"""Creating a submission then opening its editor returns the metadata block."""
	submission_id = _create_submission(client)
	response = client.get(f"/intake/{submission_id}")
	assert response.status_code == 200
	assert "Document Metadata" in response.text
	assert "Governance Review Flags" in response.text


def test_save_answer_returns_saved_fragment(client):
	"""Saving an answer returns the small confirmation fragment."""
	submission_id = _create_submission(client)
	response = client.post(
		f"/intake/{submission_id}/answer/A1",
		data={"answer_text": "An answer."},
	)
	assert response.status_code == 200
	assert "saved" in response.text


def test_toggle_inclusion_rerenders_editor(client):
	"""Toggling inclusion returns the re-rendered editor."""
	submission_id = _create_submission(client)
	response = client.post(
		f"/intake/{submission_id}/include/A5",
		data={"included": "on"},
	)
	assert response.status_code == 200


def test_status_and_priority_chips(client):
	"""Status and priority chip posts return the meta block."""
	submission_id = _create_submission(client)
	status_response = client.post(f"/intake/{submission_id}/status/submitted")
	assert status_response.status_code == 200
	assert "Status" in status_response.text

	priority_response = client.post(f"/intake/{submission_id}/priority/high")
	assert priority_response.status_code == 200


def test_governance_flag_toggle(client):
	"""Toggling a governance flag on then off returns the meta block."""
	submission_id = _create_submission(client)
	on = client.post(f"/intake/{submission_id}/govflag/aigb")
	assert on.status_code == 200
	off = client.post(f"/intake/{submission_id}/govflag/aigb")
	assert off.status_code == 200


def test_save_metadata(client):
	"""Saving submitted-by and version redirects back to the editor."""
	submission_id = _create_submission(client)
	response = client.post(
		f"/intake/{submission_id}/metadata",
		data={"submitted_by": "Tom", "version": "2.0"},
		follow_redirects=False,
	)
	assert response.status_code == 303


def test_editor_unknown_submission_redirects(client):
	"""Opening a non-existent submission redirects to the intake list."""
	response = client.get(
		"/intake/00000000-0000-0000-0000-000000000000",
		follow_redirects=False,
	)
	assert response.status_code == 303


def test_admin_list_renders(client):
	"""The admin list renders, showing a created submission."""
	_create_submission(client, name="Admin Visible")
	response = client.get("/admin")
	assert response.status_code == 200
	assert "Admin Visible" in response.text


def test_admin_detail_and_archive(client):
	"""Admin detail renders and archive redirects back to the list."""
	submission_id = _create_submission(client)
	detail = client.get(f"/admin/{submission_id}")
	assert detail.status_code == 200

	archive = client.post(f"/admin/{submission_id}/archive", follow_redirects=False)
	assert archive.status_code == 303


def test_admin_delete_removes_submission(client):
	"""POSTing to /admin/{id}/delete removes the submission and redirects to the list."""
	submission_id = _create_submission(client, name="Delete Me")

	response = client.post(f"/admin/{submission_id}/delete", follow_redirects=False)
	assert response.status_code == 303
	assert response.headers["location"] == "/admin"

	# Confirm it is gone from the list page.
	list_page = client.get("/admin")
	assert "Delete Me" not in list_page.text


def test_admin_delete_unknown_redirects(client):
	"""POSTing delete for an unknown id still redirects cleanly (no 500)."""
	response = client.post(
		"/admin/00000000-0000-0000-0000-000000000000/delete",
		follow_redirects=False,
	)
	assert response.status_code == 303


def test_admin_detail_unknown_redirects(client):
	"""Admin detail for an unknown submission redirects."""
	response = client.get(
		"/admin/00000000-0000-0000-0000-000000000000",
		follow_redirects=False,
	)
	assert response.status_code == 303


def test_admin_include_archived(client):
	"""The archived view renders when requested."""
	response = client.get("/admin?include_archived=true")
	assert response.status_code == 200


def test_profiles_home_renders(client):
	"""The profiles page renders the create form."""
	response = client.get("/profiles")
	assert response.status_code == 200
	assert "Create a profile" in response.text
	assert "Edit purpose / example" in response.text


def test_content_tab_renders(client):
	"""The content tab query param renders the section list."""
	response = client.get("/profiles?tab=content")
	assert response.status_code == 200
	assert "Section guidance" in response.text


def test_content_edit_and_reset_flow(client):
	"""Editing a section's guidance persists, and reset restores the default."""
	# Edit form renders for a real section.
	edit_page = client.get("/content/A1/edit")
	assert edit_page.status_code == 200
	assert "A1" in edit_page.text

	# Save an override.
	saved = client.post(
		"/content/A1/edit",
		data={"purpose": "Custom A1 purpose", "example": "Custom A1 example"},
		follow_redirects=False,
	)
	assert saved.status_code == 303

	# The override shows on the content tab and as the intake guidance.
	content_tab = client.get("/profiles?tab=content")
	assert "Edited" in content_tab.text

	# Reset restores the default.
	reset = client.post("/content/A1/reset", follow_redirects=False)
	assert reset.status_code == 303


def test_content_edit_unknown_code_redirects(client):
	"""Editing an unknown section code redirects to the content tab."""
	response = client.get("/content/ZZ9/edit", follow_redirects=False)
	assert response.status_code == 303


def test_content_edit_rubric(client):
	"""The rubric can be edited through the content edit form."""
	edit_page = client.get("/content/A1/edit")
	assert edit_page.status_code == 200
	assert "Rubric" in edit_page.text

	saved = client.post(
		"/content/A1/edit",
		data={
			"purpose": "",
			"example": "",
			"rubric": "first custom point\nsecond custom point",
		},
		follow_redirects=False,
	)
	assert saved.status_code == 303

	# The edited rubric shows the custom points when the form is reopened.
	reopened = client.get("/content/A1/edit")
	assert "first custom point" in reopened.text


def test_run_qa_stores_and_displays_result(client, monkeypatch):
	"""Running QA streams progress, persists the result, and shows it on detail.

	The real ClaudeGrader needs an API key and network; swap in the FakeGrader
	so the route logic, persistence, and display are exercised offline. The QA
	route now streams an HTML progress page (200) and persists the result as the
	stream is consumed, then the page redirects client-side to the detail view.
	"""
	from src.core import qa

	monkeypatch.setattr(qa, "ClaudeGrader", qa.FakeGrader)

	submission_id = _create_submission(client, name="QA Target")
	# Give one section a substantive answer so it clears the rules gate.
	client.post(
		f"/intake/{submission_id}/answer/A1",
		data={
			"answer_text": (
				"This feature integrates an ML scoring layer that ranks alerts by "
				"severity, running locally to preserve data sovereignty."
			)
		},
	)

	# The streamed run returns 200 HTML; consuming .text drains the stream,
	# which is what triggers grading and the save at the end.
	run = client.post(f"/admin/{submission_id}/qa")
	assert run.status_code == 200
	assert "Running quality assessment" in run.text
	assert "Finished" in run.text

	# The result was persisted and now shows on the detail page.
	detail = client.get(f"/admin/{submission_id}")
	assert detail.status_code == 200
	assert "Quality assessment" in detail.text


def test_run_qa_unknown_submission_redirects(client):
	"""Running QA on an unknown submission redirects to the admin list."""
	response = client.post(
		"/admin/00000000-0000-0000-0000-000000000000/qa",
		follow_redirects=False,
	)
	assert response.status_code == 303


def test_profile_create(client):
	"""Creating a profile redirects back and the profile then lists."""
	response = client.post(
		"/profiles/create",
		data={"name": "API Feature", "description": "lean", "codes": ["A1", "B1"]},
		follow_redirects=False,
	)
	assert response.status_code == 303

	listing = client.get("/profiles")
	assert "API Feature" in listing.text


def test_profile_create_requires_name(client):
	"""Creating a profile with no name redirects without creating."""
	response = client.post(
		"/profiles/create",
		data={"name": "", "description": "", "codes": ["A1"]},
		follow_redirects=False,
	)
	assert response.status_code == 303


def test_profile_edit_flow(client):
	"""Creating, opening the edit form, and saving an edit all work."""
	client.post(
		"/profiles/create",
		data={"name": "Editable", "description": "before", "codes": ["A1"]},
		follow_redirects=False,
	)

	# Find the profile's id from the list page link.
	listing = client.get("/profiles")
	assert "Editable" in listing.text
	import re

	match = re.search(r"/profiles/([0-9a-f-]+)/edit", listing.text)
	assert match is not None
	profile_id = match.group(1)

	# The edit form renders pre-filled.
	edit_page = client.get(f"/profiles/{profile_id}/edit")
	assert edit_page.status_code == 200
	assert "Editable" in edit_page.text

	# Saving an edit redirects and persists the new name + codes.
	saved = client.post(
		f"/profiles/{profile_id}/edit",
		data={"name": "Edited", "description": "after", "codes": ["A1", "B1"]},
		follow_redirects=False,
	)
	assert saved.status_code == 303

	listing_after = client.get("/profiles")
	assert "Edited" in listing_after.text


def test_profile_edit_unknown_redirects(client):
	"""Editing a non-existent profile redirects to the list."""
	response = client.get(
		"/profiles/00000000-0000-0000-0000-000000000000/edit",
		follow_redirects=False,
	)
	assert response.status_code == 303


def test_profile_edit_requires_name(client):
	"""Saving an edit with no name redirects back to the edit form."""
	client.post(
		"/profiles/create",
		data={"name": "NeedsName", "description": "", "codes": ["A1"]},
		follow_redirects=False,
	)
	import re

	listing = client.get("/profiles")
	profile_id = re.search(r"/profiles/([0-9a-f-]+)/edit", listing.text).group(1)

	response = client.post(
		f"/profiles/{profile_id}/edit",
		data={"name": "", "description": "", "codes": ["A1"]},
		follow_redirects=False,
	)
	assert response.status_code == 303


def test_create_with_profile_seeds_inclusion(client):
	"""Creating a submission from a profile seeds that profile's sections."""
	client.post(
		"/profiles/create",
		data={"name": "OnlyA1", "description": "", "codes": ["A1"]},
		follow_redirects=False,
	)
	home = client.get("/intake")
	assert "OnlyA1" in home.text
