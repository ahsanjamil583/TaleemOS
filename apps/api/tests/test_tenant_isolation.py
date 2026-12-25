import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from app.core.config import get_settings
from app.core.db import create_db_engine
from app.core.tenancy import RUNTIME_ROLE_NAME


async def _insert_test_schools_and_students(conn, school_a: uuid.UUID, school_b: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    """Insert two isolated schools and one student per school using the owner connection."""
    await conn.execute(
        text(
            "INSERT INTO schools (id, slug, name, status, timezone, locale) "
            "VALUES (:id_a, :slug_a, 'Isolation School A', 'active', 'Asia/Karachi', 'en'), "
            "(:id_b, :slug_b, 'Isolation School B', 'active', 'Asia/Karachi', 'en')"
        ),
        {
            "id_a": school_a,
            "slug_a": f"iso-a-{school_a.hex[:8]}",
            "id_b": school_b,
            "slug_b": f"iso-b-{school_b.hex[:8]}",
        },
    )
    stu_a = uuid.uuid4()
    stu_b = uuid.uuid4()
    await conn.execute(
        text(
            "INSERT INTO students (id, school_id, admission_no, full_name, status) "
            "VALUES (:stu_a, :id_a, :adm_a, 'Student Alpha', 'active'), "
            "(:stu_b, :id_b, :adm_b, 'Student Beta', 'active')"
        ),
        {
            "stu_a": stu_a,
            "id_a": school_a,
            "adm_a": f"ADM-A-{stu_a.hex[:6]}",
            "stu_b": stu_b,
            "id_b": school_b,
            "adm_b": f"ADM-B-{stu_b.hex[:6]}",
        },
    )
    return stu_a, stu_b


@pytest.mark.anyio
async def test_rls_enabled_and_forced_on_all_school_id_tables() -> None:
    """Every public table with a school_id column must have RLS enabled and forced."""
    settings = get_settings()
    engine = create_db_engine(settings)
    try:
        async with engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        """
                        SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                        FROM pg_class c
                        JOIN pg_namespace n ON n.oid = c.relnamespace
                        JOIN information_schema.columns col
                          ON col.table_schema = n.nspname
                         AND col.table_name = c.relname
                         AND col.column_name = 'school_id'
                        WHERE n.nspname = 'public'
                          AND c.relkind = 'r'
                        ORDER BY c.relname
                        """
                    )
                )
            ).all()
        assert len(rows) > 100
        missing_rls = [
            r.relname for r in rows if not (r.relrowsecurity and r.relforcerowsecurity)
        ]
        assert missing_rls == [], f"Tables missing FORCE ROW LEVEL SECURITY: {missing_rls}"
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_tenant_isolation_no_context_and_empty_context_return_zero_rows() -> None:
    """No tenant context or empty tenant context must fail closed with 0 rows."""
    settings = get_settings()
    engine = create_db_engine(settings)
    school_a = uuid.uuid4()
    school_b = uuid.uuid4()
    try:
        async with engine.connect() as conn:
            trans = await conn.begin()
            try:
                await _insert_test_schools_and_students(conn, school_a, school_b)

                # Switch to runtime role inside the transaction without setting app.current_school_id
                await conn.execute(text(f"SET LOCAL ROLE {RUNTIME_ROLE_NAME}"))
                count_unset = await conn.scalar(text("SELECT count(*) FROM students"))
                assert count_unset == 0

                # Explicitly set empty tenant context
                await conn.execute(text("SELECT set_config('app.current_school_id', '', true)"))
                count_empty = await conn.scalar(text("SELECT count(*) FROM students"))
                assert count_empty == 0
            finally:
                await trans.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_tenant_isolation_cross_tenant_read_update_insert_blocked() -> None:
    """Scoped to A: cannot read B, UPDATE B returns 0 rows, INSERT for B raises policy violation."""
    settings = get_settings()
    engine = create_db_engine(settings)
    school_a = uuid.uuid4()
    school_b = uuid.uuid4()
    try:
        async with engine.connect() as conn:
            trans = await conn.begin()
            try:
                stu_a, stu_b = await _insert_test_schools_and_students(conn, school_a, school_b)

                await conn.execute(text(f"SET LOCAL ROLE {RUNTIME_ROLE_NAME}"))
                await conn.execute(
                    text("SELECT set_config('app.current_school_id', :sid, true)"),
                    {"sid": str(school_a)},
                )

                # Can read A, cannot read B
                visible_a = await conn.scalar(
                    text("SELECT id FROM students WHERE id = :id"), {"id": stu_a}
                )
                visible_b = await conn.scalar(
                    text("SELECT id FROM students WHERE id = :id"), {"id": stu_b}
                )
                assert visible_a == stu_a
                assert visible_b is None

                # UPDATE B's row must affect 0 rows
                update_res = await conn.execute(
                    text("UPDATE students SET full_name = 'Tampered' WHERE id = :id"),
                    {"id": stu_b},
                )
                assert update_res.rowcount == 0

                # INSERT for B must violate RLS WITH CHECK policy
                sp = await conn.begin_nested()
                with pytest.raises((ProgrammingError, DBAPIError)):
                    await conn.execute(
                        text(
                            "INSERT INTO students (id, school_id, admission_no, full_name, status) "
                            "VALUES (:id, :sid, 'ADM-FORGED', 'Forged Student', 'active')"
                        ),
                        {"id": uuid.uuid4(), "sid": school_b},
                    )
                await sp.rollback()
            finally:
                await trans.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_runtime_role_cannot_drop_table_or_disable_rls() -> None:
    """taleemos_runtime must not be able to DROP TABLE or DISABLE ROW LEVEL SECURITY."""
    settings = get_settings()
    engine = create_db_engine(settings)
    try:
        async with engine.connect() as conn:
            trans = await conn.begin()
            try:
                await conn.execute(text(f"SET LOCAL ROLE {RUNTIME_ROLE_NAME}"))

                sp1 = await conn.begin_nested()
                with pytest.raises((ProgrammingError, DBAPIError)):
                    await conn.execute(text("DROP TABLE students"))
                await sp1.rollback()

                sp2 = await conn.begin_nested()
                with pytest.raises((ProgrammingError, DBAPIError)):
                    await conn.execute(text("ALTER TABLE students DISABLE ROW LEVEL SECURITY"))
                await sp2.rollback()
            finally:
                await trans.rollback()
    finally:
        await engine.dispose()
