from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.core.db import Base
import app.modules.admissions.models  # noqa: F401
import app.modules.approvals.models  # noqa: F401
import app.modules.attendance.models  # noqa: F401
import app.modules.auth.models  # noqa: F401
import app.modules.communications.models  # noqa: F401
import app.modules.conduct.models  # noqa: F401
import app.modules.documents.models  # noqa: F401
import app.modules.exams.models  # noqa: F401
import app.modules.files.models  # noqa: F401
import app.modules.finance.models  # noqa: F401
import app.modules.forms.models  # noqa: F401
import app.modules.guardians.models  # noqa: F401
import app.modules.homework.models  # noqa: F401
import app.modules.imports.models  # noqa: F401
import app.modules.notifications.models  # noqa: F401
import app.modules.operations.models  # noqa: F401
import app.modules.payroll.models  # noqa: F401
import app.modules.pilot.models  # noqa: F401
import app.modules.planning.models  # noqa: F401
import app.modules.platform.models  # noqa: F401
import app.modules.registration.models  # noqa: F401
import app.modules.rollover.models  # noqa: F401
import app.modules.setup.models  # noqa: F401
import app.modules.staff.models  # noqa: F401
import app.modules.staff_ops.models  # noqa: F401
import app.modules.students.models  # noqa: F401
import app.modules.tenancy.models  # noqa: F401
import app.modules.timetable.models  # noqa: F401
import app.workers.models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    return get_settings().database_url


IGNORED_PARTIAL_INDEXES = {
    "uq_enrolments_active_primary",
    "uq_school_calendars_year_campus",
}


def include_object(obj, name, type_, reflected, compare_to):
    if type_ == "index" and name in IGNORED_PARTIAL_INDEXES:
        return False
    return True


def run_migrations_offline() -> None:
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = get_url()
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
