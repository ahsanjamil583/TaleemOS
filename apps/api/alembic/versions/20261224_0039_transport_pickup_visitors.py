"""Add transport_routes, transport_riders, pickup_grants, pickup_handovers, and visitor_logs with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0039"
down_revision = "20261224_0038"
branch_labels = None
depends_on = None


def _enable_school_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table_name}_school_isolation ON {table_name}
        USING (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        WITH CHECK (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        """
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table_name} TO taleemos_runtime")


def upgrade() -> None:
    op.create_table(
        "transport_routes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("route_name", sa.String(120), nullable=False),
        sa.Column("vehicle_no", sa.String(48), nullable=False),
        sa.Column("driver_name", sa.String(120), nullable=False),
        sa.Column("fee_rule_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.UniqueConstraint("school_id", "id", name="uq_transport_routes_school_id_id"),
    )
    op.create_index("ix_transport_routes_school_id", "transport_routes", ["school_id"])

    op.create_table(
        "transport_riders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("route_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("stop_name", sa.String(120), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        sa.CheckConstraint("status IN ('active', 'ended')", name="ck_transport_rider_status"),
        sa.ForeignKeyConstraint(["school_id", "route_id"], ["transport_routes.school_id", "transport_routes.id"], name="fk_tr_route_school", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["school_id", "student_id"], ["students.school_id", "students.id"], name="fk_tr_student_school", ondelete="CASCADE"),
    )
    op.create_index("ix_transport_riders_school_id", "transport_riders", ["school_id"])

    op.create_table(
        "pickup_grants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("authorized_person_name", sa.String(160), nullable=False),
        sa.Column("relationship", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        sa.UniqueConstraint("school_id", "id", name="uq_pickup_grants_school_id_id"),
        sa.CheckConstraint("status IN ('active', 'revoked', 'expired')", name="ck_pickup_grant_status"),
        sa.ForeignKeyConstraint(["school_id", "student_id"], ["students.school_id", "students.id"], name="fk_pg_student_school", ondelete="CASCADE"),
    )
    op.create_index("ix_pickup_grants_school_id", "pickup_grants", ["school_id"])

    op.create_table(
        "pickup_handovers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("grant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("physical_id_checked", sa.Boolean(), nullable=False),
        sa.Column("handed_over_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("handed_over_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["school_id", "grant_id"], ["pickup_grants.school_id", "pickup_grants.id"], name="fk_ph_grant_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_pickup_handovers_school_id", "pickup_handovers", ["school_id"])

    op.create_table(
        "visitor_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("visitor_name", sa.String(160), nullable=False),
        sa.Column("purpose", sa.String(200), nullable=False),
        sa.Column("host_staff_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("checked_out_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_visitor_logs_school_id", "visitor_logs", ["school_id"])

    for tbl in ("transport_routes", "transport_riders", "pickup_grants", "pickup_handovers", "visitor_logs"):
        _enable_school_rls(tbl)


def downgrade() -> None:
    for tbl in ("visitor_logs", "pickup_handovers", "pickup_grants", "transport_riders", "transport_routes"):
        op.drop_table(tbl)
