"""Alembic environment. Migrations run as the schema-owner role (MIGRATION_DATABASE_URL)."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from opspilot_api.audit import models as _audit  # noqa: F401
from opspilot_api.core.config import get_settings
from opspilot_api.core.db import Base
from opspilot_api.imports import models as _imports  # noqa: F401
from opspilot_api.inventory import models as _inventory  # noqa: F401
from opspilot_api.proposals import models as _proposals  # noqa: F401
from opspilot_api.tenancy import models as _tenancy  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _url() -> str:
    return config.get_main_option("sqlalchemy.url") or get_settings().migration_database_url


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
