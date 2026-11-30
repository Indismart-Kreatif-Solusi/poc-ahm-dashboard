import logging
from logging.config import fileConfig

from alembic.util import CommandError
from sqlalchemy import create_engine, pool
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import SQLModel

from alembic import context
from app.config import settings
from app.core.request_logging import redact_exception_details
from app.models import auth, monitoring  # noqa: F401 — register tables in SQLModel.metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = SQLModel.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        settings.database_url, poolclass=pool.NullPool, hide_parameters=True
    )
    plogger = connectable.pool.logger
    if not isinstance(plogger, logging.Logger):
        plogger = plogger.logger
    plogger.addFilter(redact_exception_details)
    logging.getLogger("psycopg").addFilter(redact_exception_details)
    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, compare_type=True
        )
        with context.begin_transaction():
            context.run_migrations()


try:
    if context.is_offline_mode():
        run_migrations_offline()
    else:
        run_migrations_online()
except SQLAlchemyError as exc:
    raise CommandError(f"Database migration failed ({type(exc).__name__})") from None
