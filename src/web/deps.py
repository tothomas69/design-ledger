"""Shared web dependencies: database sessions and the template environment.

The engine and session factory are built once at import. FastAPI's dependency
system yields a session per request via get_session, committing on success and
rolling back on error \u2014 the request is the transaction boundary, mirroring the
design used throughout the app.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from dotenv import load_dotenv
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from src.core.db import build_engine, build_session_factory, get_database_url

load_dotenv()

_engine = build_engine(get_database_url())
_session_factory = build_session_factory(_engine)

_TEMPLATE_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATE_DIR))


def get_session() -> Iterator[Session]:
	"""Yield a request-scoped session, committing on success.

	FastAPI calls this per request. The session commits if the handler returns
	normally and rolls back if it raises, then always closes.

	Yields:
		An active Session for the duration of the request.
	"""
	session = _session_factory()
	try:
		yield session
		session.commit()
	except Exception:
		session.rollback()
		raise
	finally:
		session.close()
