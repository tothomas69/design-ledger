"""Shared pytest fixtures for DesignLedger.

The db_session fixture gives each test a fresh, isolated in-memory SQLite
database with every table created. In-memory means it is fast and leaves no
artifacts; per-test means no test can see another's data. Postgres-specific
behaviour (migrations, native types) is validated separately against the real
container, not here.
"""

import pytest
from sqlalchemy.orm import Session

from src.core.db import build_engine, build_session_factory
from src.core.models import Base

IN_MEMORY_SQLITE_URL = "sqlite:///:memory:"


@pytest.fixture
def db_session() -> Session:
	"""Yield a session bound to a fresh in-memory database with tables created.

	The engine is created per test so each test starts from an empty schema.
	The session is closed and the engine disposed on teardown.
	"""
	engine = build_engine(IN_MEMORY_SQLITE_URL)
	Base.metadata.create_all(engine)
	session_factory = build_session_factory(engine)
	session = session_factory()
	try:
		yield session
	finally:
		session.close()
		engine.dispose()
