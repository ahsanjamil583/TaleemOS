"""Operations v2 corrections: payment_status tracking and assets.report_issue RBAC split.

Revision ID: 20261230_0069
Revises: 20261230_0068
Create Date: 2026-12-30 14:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261230_0069"
down_revision: str | None = "20261230_0068"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PAYMENT_STATUS_CHECK = "payment_status IN ('not_required', 'pending', 'paid', 'linked')"


def upgrade() -> None:
    for table, ck_name in (
        ("stock_movements", "ck_stock_mov_payment_status"),
        ("school_assets", "ck_asset_payment_status"),
        ("asset_maintenance_logs", "ck_aml_payment_status"),
    ):
        op.add_column(
            table,
            sa.Column("payment_status", sa.String(24), nullable=False, server_default="not_required"),
        )
        op.create_check_constraint(ck_name, table, _PAYMENT_STATUS_CHECK)
        op.execute(f"UPDATE {table} SET payment_status = 'linked' WHERE cashbook_entry_id IS NOT NULL")

    # Separate assets.report_issue from assets.maintenance:
    # grant assets.report_issue to owner, principal, teacher, storekeeper; remove assets.maintenance from teacher.
    for role_code in ("owner", "principal", "teacher", "storekeeper"):
        op.execute(
            sa.text(
                """
                INSERT INTO role_permissions (id, school_id, role_id, permission_key)
                SELECT gen_random_uuid(), r.school_id, r.id, 'assets.report_issue'
                FROM roles r
                WHERE r.is_system = true AND r.code = :code
                  AND NOT EXISTS (
                      SELECT 1 FROM role_permissions rp
                      WHERE rp.school_id = r.school_id AND rp.role_id = r.id AND rp.permission_key = 'assets.report_issue'
                  )
                """
            ).bindparams(code=role_code)
        )

    op.execute(
        sa.text(
            """
            DELETE FROM role_permissions rp
            USING roles r
            WHERE rp.role_id = r.id
              AND rp.school_id = r.school_id
              AND r.is_system = true
              AND r.code = 'teacher'
              AND rp.permission_key = 'assets.maintenance'
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (id, school_id, role_id, permission_key)
            SELECT gen_random_uuid(), r.school_id, r.id, 'assets.maintenance'
            FROM roles r
            WHERE r.is_system = true AND r.code = 'teacher'
              AND NOT EXISTS (
                  SELECT 1 FROM role_permissions rp
                  WHERE rp.school_id = r.school_id AND rp.role_id = r.id AND rp.permission_key = 'assets.maintenance'
              )
            """
        )
    )
    op.execute("DELETE FROM role_permissions WHERE permission_key = 'assets.report_issue'")

    for table, ck_name in (
        ("asset_maintenance_logs", "ck_aml_payment_status"),
        ("school_assets", "ck_asset_payment_status"),
        ("stock_movements", "ck_stock_mov_payment_status"),
    ):
        op.drop_constraint(ck_name, table, type_="check")
        op.drop_column(table, "payment_status")
