"""Connect every approval area: one waiting request per record, and a place for refused records.

Existing requests are kept. If a record already has several waiting requests, the newest stays
waiting and the older ones are marked cancelled.

Revision ID: 20261227_0058
Revises: 20261227_0057
Create Date: 2026-12-27
"""

from alembic import op

revision = "20261227_0058"
down_revision = "20261227_0057"
branch_labels = None
depends_on = None

REQUESTS, CASHBOOK, CIRCULARS = "approval_requests", "cashbook_entries", "circulars"
ONE_WAITING = "uq_approval_requests_one_waiting"


def _statuses(name: str, table: str, values: tuple[str, ...]) -> None:
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, f"status IN ({', '.join(repr(v) for v in values)})")


def _update(table: str, sql: str) -> None:
    # The table owner must see every school's rows.
    op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute(sql)
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def upgrade() -> None:
    _statuses(
        "ck_approval_requests_status",
        REQUESTS,
        ("pending", "approved", "rejected", "returned", "expired", "cancelled"),
    )
    _statuses("ck_cashbook_status", CASHBOOK, ("posted", "pending_approval", "rejected", "reversed"))
    _statuses("ck_circulars_status", CIRCULARS, ("published", "pending_approval", "rejected", "cancelled"))
    _update(
        REQUESTS,
        f"""
        UPDATE {REQUESTS} SET status = 'cancelled' WHERE id IN (
            SELECT id FROM (
                SELECT id, row_number() OVER (
                    PARTITION BY school_id, target_type, target_id ORDER BY created_at DESC, id
                ) AS place FROM {REQUESTS} WHERE status = 'pending'
            ) waiting WHERE place > 1
        )
        """,
    )
    op.execute(
        f"CREATE UNIQUE INDEX {ONE_WAITING} ON {REQUESTS} (school_id, target_type, target_id) "
        "WHERE status = 'pending'"
    )


def downgrade() -> None:
    op.execute(f"DROP INDEX {ONE_WAITING}")
    _update(REQUESTS, f"UPDATE {REQUESTS} SET status = 'expired' WHERE status = 'cancelled'")
    _update(CASHBOOK, f"UPDATE {CASHBOOK} SET status = 'reversed' WHERE status = 'rejected'")
    _update(
        CIRCULARS,
        f"UPDATE {CIRCULARS} SET status = 'cancelled' WHERE status IN ('pending_approval', 'rejected')",
    )
    _statuses(
        "ck_approval_requests_status", REQUESTS, ("pending", "approved", "rejected", "returned", "expired")
    )
    _statuses("ck_cashbook_status", CASHBOOK, ("posted", "pending_approval", "reversed"))
    _statuses("ck_circulars_status", CIRCULARS, ("published", "cancelled"))
