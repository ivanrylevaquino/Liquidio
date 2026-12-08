import sys
import os
from logging.config import fileConfig

# Add project root to sys.path so app modules are discoverable
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sqlalchemy import engine_from_config, pool
from alembic import context

from backend.app.core.config import settings
from backend.app.models import Base

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Dynamically set the database URL from application configuration (.env / env var).
# '%' (URL-encoded passwords) must be doubled for the ini-file parser.
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL.replace("%", "%%"))

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Model MetaData for autogenerate support
target_metadata = Base.metadata

def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )

    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    # Use config section with dynamically set URL
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = settings.DATABASE_URL

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True, # Essential for SQLite ALTER TABLE support
        )

        with context.begin_transaction():
            context.run_migrations()
            if connection.dialect.name == "postgresql":
                enable_row_level_security(connection)


def enable_row_level_security(connection) -> None:
    """
    Supabase publishes every table in the public schema through its REST API (anon key).
    Row Level Security with no policies closes that door; the app connects as the table
    owner, which RLS does not restrict. Runs after every migration, so new tables are covered.
    """
    connection.exec_driver_sql(
        """
        DO $$
        DECLARE r record;
        BEGIN
          FOR r IN SELECT tablename FROM pg_tables WHERE schemaname = current_schema() LOOP
            EXECUTE 'ALTER TABLE ' || quote_ident(r.tablename) || ' ENABLE ROW LEVEL SECURITY';
          END LOOP;
        END $$;
        """
    )

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
