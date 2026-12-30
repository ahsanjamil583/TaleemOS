"""Batch 2 finance: guardian payment proof submissions, allocations, and review history.

Revision ID: 20261228_0061
Revises: 20261228_0060
Create Date: 2026-12-28 20:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "20261228_0061"
down_revision: str | None = "20261228_0060"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SAME_SCHOOL = "school_id = current_setting('app.current_school_id', true)::uuid"
SUBMISSIONS = "fee_payment_submissions"
SUB_ALLOCS = "fee_payment_submission_allocations"
REV_HISTORY = "fee_payment_review_history"


def _apply_rls(table: str) -> None:
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO taleemos_runtime")
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_tenant_isolation ON {table} USING ({SAME_SCHOOL}) WITH CHECK ({SAME_SCHOOL})"
    )


def upgrade() -> None:
    op.create_table(
        SUBMISSIONS,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("guardian_id", UUID(as_uuid=True), nullable=False),
        sa.Column("submitted_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payment_method", sa.String(32), nullable=False),
        sa.Column("receiving_account_id", UUID(as_uuid=True), nullable=True),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("transaction_reference", sa.String(120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("proof_file_id", UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("rejection_reason", sa.String(300), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_payment_id", UUID(as_uuid=True), nullable=True),
        sa.Column("superseded_by_id", UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_fps_school_id_id"),
        sa.CheckConstraint("amount_paisa > 0", name="ck_fps_amount_pos"),
        sa.CheckConstraint(
            "payment_method IN ('bank_transfer', 'bank_deposit', 'jazzcash', 'easypaisa', 'raast', 'other')",
            name="ck_fps_method",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'withdrawn', 'superseded')",
            name="ck_fps_status",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "guardian_id"], ["guardians.school_id", "guardians.id"],
            name="fk_fps_guardian_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "receiving_account_id"], ["school_payment_accounts.school_id", "school_payment_accounts.id"],
            name="fk_fps_account_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "proof_file_id"], ["stored_files.school_id", "stored_files.id"],
            name="fk_fps_proof_file_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "approved_payment_id"], ["fee_payments.school_id", "fee_payments.id"],
            name="fk_fps_payment_school", ondelete="SET NULL",
        ),
    )
    op.create_index("ix_fps_school_status", SUBMISSIONS, ["school_id", "status", "created_at"])
    op.create_index("ix_fps_school_guardian", SUBMISSIONS, ["school_id", "guardian_id", "created_at"])
    _apply_rls(SUBMISSIONS)

    op.create_table(
        SUB_ALLOCS,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("submission_id", UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", UUID(as_uuid=True), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("amount_paisa > 0", name="ck_fpsa_amount_pos"),
        sa.ForeignKeyConstraint(
            ["school_id", "submission_id"], [f"{SUBMISSIONS}.school_id", f"{SUBMISSIONS}.id"],
            name="fk_fpsa_submission_school", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "student_id"], ["students.school_id", "students.id"],
            name="fk_fpsa_student_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "invoice_id"], ["fee_invoices.school_id", "fee_invoices.id"],
            name="fk_fpsa_invoice_school", ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_fpsa_submission", SUB_ALLOCS, ["school_id", "submission_id"])
    op.create_index("ix_fpsa_student", SUB_ALLOCS, ["school_id", "student_id"])
    _apply_rls(SUB_ALLOCS)

    op.create_table(
        REV_HISTORY,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("submission_id", UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("actor_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reason", sa.String(300), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "action IN ('submitted', 'resubmitted', 'withdrawn', 'approved', 'rejected')",
            name="ck_fprh_action",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "submission_id"], [f"{SUBMISSIONS}.school_id", f"{SUBMISSIONS}.id"],
            name="fk_fprh_submission_school", ondelete="CASCADE",
        ),
    )
    op.create_index("ix_fprh_submission", REV_HISTORY, ["school_id", "submission_id", "created_at"])
    _apply_rls(REV_HISTORY)


def downgrade() -> None:
    op.drop_table(REV_HISTORY)
    op.drop_table(SUB_ALLOCS)
    op.drop_table(SUBMISSIONS)
