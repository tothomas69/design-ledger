from logging.config import fileConfig

from dotenv import load_dotenv
from sqlalchemy import engine_from_config, pool

from alembic import context
from src.core.db import get_database_url
from src.core.models import Base

# Load .env so `alembic` run from the repo root picks up DATABASE_URL without
# the developer having to export it manually. The application entrypoint loads
# its own environment separately; this call only serves the migration CLI.
load_dotenv()

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
	fileConfig(config.config_file_name)

# Target metadata for autogenerate. The models register themselves on
# Base.metadata at import, so Alembic can diff the live schema against them.
target_metadata = Base.metadata


def _resolve_database_url() -> str:
	"""Return the connection URL from the environment.

	Alembic uses the same DATABASE_URL as the application rather than the
	placeholder in alembic.ini, so migrations always run against the configured
	database and there is a single source of truth for the connection string.
	"""
	return get_database_url()


# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
	"""Run migrations in 'offline' mode.

	This configures the context with just a URL
	and not an Engine, though an Engine is acceptable
	here as well.  By skipping the Engine creation
	we don't even need a DBAPI to be available.

	Calls to context.execute() here emit the given string to the
	script output.

	"""
	url = _resolve_database_url()
	context.configure(
		url=url,
		target_metadata=target_metadata,
		literal_binds=True,
		dialect_opts={"paramstyle": "named"},
	)

	with context.begin_transaction():
		context.run_migrations()


def run_migrations_online() -> None:
	"""Run migrations in 'online' mode.

	In this scenario we need to create an Engine
	and associate a connection with the context.

	"""
	configuration = config.get_section(config.config_ini_section, {})
	configuration["sqlalchemy.url"] = _resolve_database_url()
	connectable = engine_from_config(
		configuration,
		prefix="sqlalchemy.",
		poolclass=pool.NullPool,
	)

	with connectable.connect() as connection:
		context.configure(connection=connection, target_metadata=target_metadata)

		with context.begin_transaction():
			context.run_migrations()


if context.is_offline_mode():
	run_migrations_offline()
else:
	run_migrations_online()
