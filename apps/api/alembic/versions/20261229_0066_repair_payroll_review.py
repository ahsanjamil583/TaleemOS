"""Repair deployments that ran 0064 before the payroll review flag was added."""

from alembic import op

revision = "20261229_0066"
down_revision = "20261229_0065"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE payroll_runs ADD COLUMN IF NOT EXISTS "
        "legacy_review_required boolean NOT NULL DEFAULT false"
    )
    op.execute(
        "UPDATE payroll_runs SET legacy_review_required = true "
        "WHERE status = 'posted' AND NOT legacy_review_required"
    )


def downgrade() -> None:
    # The canonical 0064 schema already owns this column and its review flags.
    pass
