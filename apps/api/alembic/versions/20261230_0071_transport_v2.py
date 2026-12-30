"""Transport v2: route status, capacity, campus scope, transfer history, and delay alert logs.

Revision ID: 20261230_0071
Revises: 20261230_0070
Create Date: 2026-12-30 22:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "20261230_0071"
down_revision: str | None = "20261230_0070"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SAME_SCHOOL = "school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid"


def upgrade() -> None:
    op.add_column("transport_routes", sa.Column("campus_id", UUID(as_uuid=True), nullable=True))
    op.add_column("transport_routes", sa.Column("seating_capacity", sa.Integer(), nullable=True))
    op.add_column(
        "transport_routes",
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
    )
    op.add_column(
        "transport_routes",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.add_column(
        "transport_routes",
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_check_constraint(
        "ck_transport_route_status", "transport_routes", "status IN ('active', 'inactive')"
    )
    op.create_check_constraint(
        "ck_transport_route_capacity_pos",
        "transport_routes",
        "seating_capacity IS NULL OR seating_capacity > 0",
    )
    op.create_foreign_key(
        "fk_transport_route_campus",
        "transport_routes",
        "campuses",
        ["school_id", "campus_id"],
        ["school_id", "id"],
        ondelete="RESTRICT",
    )

    op.add_column("transport_riders", sa.Column("end_reason", sa.String(300), nullable=True))
    op.add_column(
        "transport_riders",
        sa.Column("transferred_to_route_id", UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "transport_riders",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_foreign_key(
        "fk_tr_transfer_route_school",
        "transport_riders",
        "transport_routes",
        ["school_id", "transferred_to_route_id"],
        ["school_id", "id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_transport_riders_school_route_status",
        "transport_riders",
        ["school_id", "route_id", "status"],
    )
    op.create_index(
        "ix_transport_riders_school_student_status",
        "transport_riders",
        ["school_id", "student_id", "status"],
    )

    op.create_table(
        "transport_delay_alerts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("route_id", UUID(as_uuid=True), nullable=False),
        sa.Column("delay_minutes", sa.Integer(), nullable=True),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("recipient_student_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recipient_guardian_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("delivery_status", sa.String(24), nullable=False, server_default="queued"),
        sa.Column("sent_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["school_id", "route_id"],
            ["transport_routes.school_id", "transport_routes.id"],
            name="fk_tda_route_school",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_transport_delay_alerts_school_id", "transport_delay_alerts", ["school_id"])
    op.create_index("ix_transport_delay_alerts_route_id", "transport_delay_alerts", ["route_id"])
    op.execute(
        "CREATE UNIQUE INDEX uq_transport_delay_idem ON transport_delay_alerts "
        "(school_id, route_id, idempotency_key) WHERE idempotency_key IS NOT NULL"
    )
    op.execute("ALTER TABLE transport_delay_alerts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE transport_delay_alerts FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY transport_delay_alerts_tenant_isolation ON transport_delay_alerts "
        f"USING ({SAME_SCHOOL}) WITH CHECK ({SAME_SCHOOL})"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_transport_delay_idem")
    op.drop_table("transport_delay_alerts")

    op.drop_index("ix_transport_riders_school_student_status", table_name="transport_riders")
    op.drop_index("ix_transport_riders_school_route_status", table_name="transport_riders")
    op.drop_constraint("fk_tr_transfer_route_school", "transport_riders", type_="foreignkey")
    op.drop_column("transport_riders", "created_at")
    op.drop_column("transport_riders", "transferred_to_route_id")
    op.drop_column("transport_riders", "end_reason")

    op.drop_constraint("fk_transport_route_campus", "transport_routes", type_="foreignkey")
    op.drop_constraint("ck_transport_route_capacity_pos", "transport_routes", type_="check")
    op.drop_constraint("ck_transport_route_status", "transport_routes", type_="check")
    op.drop_column("transport_routes", "updated_at")
    op.drop_column("transport_routes", "created_at")
    op.drop_column("transport_routes", "status")
    op.drop_column("transport_routes", "seating_capacity")
    op.drop_column("transport_routes", "campus_id")
