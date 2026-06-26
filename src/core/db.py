"""Database engine and session management for DesignLedger.

This is the only module that knows how to connect to a database. Everything
else in the application receives a Session and stays ignorant of connection
mechanics. That keeps the persistence boundary in one place and lets tests
point at an in-memory SQLite database while dev and production use Postgres.

The connection string comes from the DATABASE_URL environment variable. For
local development this points at the Docker Postgres container (see
docker-compose.yml and .env.example). Tests construct their own in-memory
engine directly via build_engine, bypassing the environment entirely.
"""

from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

DATABASE_URL_ENV_VAR = "DATABASE_URL"


def get_database_url() -> str:
	"""Return the configured database URL from the environment.

	Returns:
		The DATABASE_URL value.

	Raises:
		RuntimeError: If DATABASE_URL is not set. We fail loudly rather than
			silently falling back to a default, because a wrong database
			target is a dangerous thing to guess at.
	"""
	url = os.environ.get(DATABASE_URL_ENV_VAR)
	if not url:
		raise RuntimeError(
			f"{DATABASE_URL_ENV_VAR} is not set. Copy .env.example to .env "
			f"and set the connection string, or export it in your shell."
		)
	return url


def build_engine(database_url: str) -> Engine:
	"""Construct a SQLAlchemy engine for the given URL.

	Centralised so both the application and the test suite create engines the
	same way, including the SQLite-specific argument needed to share an
	in-memory database across a session.

	Args:
		database_url: A SQLAlchemy connection URL.

	Returns:
		A configured Engine.
	"""
	assert database_url, "database_url must be a non-empty string"
	connect_args: dict[str, object] = {}
	if database_url.startswith("sqlite"):
		# SQLite defaults to rejecting cross-thread use; Streamlit and the
		# test fixtures touch the connection from more than one thread.
		connect_args["check_same_thread"] = False
	return create_engine(database_url, connect_args=connect_args, future=True)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
	"""Return a session factory bound to the given engine.

	Args:
		engine: The engine sessions should bind to.

	Returns:
		A sessionmaker that produces Session objects.
	"""
	return sessionmaker(bind=engine, expire_on_commit=False, future=True)
