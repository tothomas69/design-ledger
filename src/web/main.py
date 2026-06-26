"""DesignLedger web application entry point.

Run with:  uvicorn src.web.main:app --reload

Mounts static assets, registers the route modules, and redirects the root to
the intake page.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.web.routes import admin, intake, profiles

app = FastAPI(title="DesignLedger")

_STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")

app.include_router(intake.router)
app.include_router(admin.router)
app.include_router(profiles.router)


@app.get("/")
def root() -> RedirectResponse:
	"""Send the bare root to the intake page."""
	return RedirectResponse("/intake")
