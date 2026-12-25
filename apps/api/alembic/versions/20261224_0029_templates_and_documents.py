"""Add print_templates and issued_documents tables with PostgreSQL RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0029"
down_revision = "20261224_0028"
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
        "print_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("doc_type", sa.String(48), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("logo_url", sa.String(500), nullable=True),
        sa.Column("header_text", sa.String(300), nullable=False),
        sa.Column("body_wording", sa.Text(), nullable=False, server_default=""),
        sa.Column("fields_json", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("signature_label", sa.String(120), nullable=False, server_default="Principal"),
        sa.Column("authorized_signer_name", sa.String(120), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_print_templates_school_id_id"),
        sa.UniqueConstraint("school_id", "doc_type", "version", name="uq_print_templates_type_ver"),
        sa.CheckConstraint(
            "doc_type IN ('id_card', 'admission_letter', 'leaving_certificate', "
            "'character_certificate', 'achievement_award', 'staff_experience', "
            "'report_card', 'challan', 'receipt', 'exam_slip')",
            name="ck_print_templates_doc_type",
        ),
    )
    op.create_index("ix_print_templates_school_id", "print_templates", ["school_id"])

    op.create_table(
        "issued_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("template_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("doc_type", sa.String(48), nullable=False),
        sa.Column("document_number", sa.String(64), nullable=False),
        sa.Column("subject_type", sa.String(16), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_name", sa.String(200), nullable=False),
        sa.Column("logo_snapshot_url", sa.String(500), nullable=True),
        sa.Column("header_snapshot", sa.String(300), nullable=False),
        sa.Column("signature_snapshot", sa.String(200), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("pdf_bytes", sa.LargeBinary(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="issued"),
        sa.Column("issued_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_issued_documents_school_id_id"),
        sa.UniqueConstraint("school_id", "document_number", name="uq_issued_documents_number"),
        sa.CheckConstraint("subject_type IN ('student', 'staff')", name="ck_issued_documents_subject_type"),
        sa.CheckConstraint("status IN ('draft', 'approved', 'issued', 'revoked')", name="ck_issued_documents_status"),
    )
    op.create_index("ix_issued_documents_school_id", "issued_documents", ["school_id"])
    op.create_index("ix_issued_documents_subject_id", "issued_documents", ["subject_id"])

    _enable_school_rls("print_templates")
    _enable_school_rls("issued_documents")


def downgrade() -> None:
    op.drop_table("issued_documents")
    op.drop_table("print_templates")
