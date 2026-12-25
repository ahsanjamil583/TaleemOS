"""Add staff_profiles and teaching_assignments tables with PostgreSQL RLS.

Revision ID: 20261224_0010
Revises: 20261224_0009
Create Date: 2026-12-24 21:40:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0010"
down_revision: Union[str, Sequence[str], None] = "20261224_0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHOOL_OWNED_TABLES = ("staff_profiles", "teaching_assignments")


def upgrade() -> None:
    op.create_table(
        "staff_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("campus_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("employee_code", sa.String(length=50), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("designation", sa.String(length=120), nullable=False),
        sa.Column("qualification", sa.String(length=200), nullable=True),
        sa.Column("joined_on", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "campus_id"],
            ["campuses.school_id", "campuses.id"],
            name="fk_staff_profiles_campus_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "membership_id"],
            ["memberships.school_id", "memberships.id"],
            name="fk_staff_profiles_membership_school",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "employee_code", name="uq_staff_profiles_school_code"),
        sa.UniqueConstraint("school_id", "id", name="uq_staff_profiles_school_id_id"),
        sa.UniqueConstraint("school_id", "membership_id", name="uq_staff_profiles_school_membership"),
    )
    op.create_index("ix_staff_profiles_school_id", "staff_profiles", ["school_id"], unique=False)

    op.create_table(
        "teaching_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("staff_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("ends_on IS NULL OR ends_on >= starts_on", name="ck_teaching_dates"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_teaching_assignments_section_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "staff_profile_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_teaching_assignments_staff_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "subject_id"],
            ["subjects.school_id", "subjects.id"],
            name="fk_teaching_assignments_subject_school",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_teaching_assignments_school_id_id"),
    )
    op.create_index("ix_teaching_assignments_school_id", "teaching_assignments", ["school_id"], unique=False)

    for table in SCHOOL_OWNED_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO taleemos_runtime;")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
            WITH CHECK (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid);
            """
        )


def downgrade() -> None:
    for table in reversed(SCHOOL_OWNED_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
        op.execute(f"REVOKE SELECT, INSERT, UPDATE, DELETE ON {table} FROM taleemos_runtime;")

    op.drop_index("ix_teaching_assignments_school_id", table_name="teaching_assignments")
    op.drop_table("teaching_assignments")
    op.drop_index("ix_staff_profiles_school_id", table_name="staff_profiles")
    op.drop_table("staff_profiles")
