"""Add library, stock, and asset maintenance tables with PostgreSQL RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0038"
down_revision = "20261224_0037"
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
        "library_titles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("isbn", sa.String(32), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("author", sa.String(160), nullable=False),
        sa.UniqueConstraint("school_id", "id", name="uq_library_titles_school_id_id"),
    )
    op.create_index("ix_library_titles_school_id", "library_titles", ["school_id"])

    op.create_table(
        "library_copies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("barcode", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="available"),
        sa.UniqueConstraint("school_id", "id", name="uq_library_copies_school_id_id"),
        sa.UniqueConstraint("school_id", "barcode", name="uq_library_copies_barcode"),
        sa.CheckConstraint("status IN ('available', 'on_loan', 'lost', 'retired')", name="ck_lib_copy_status"),
        sa.ForeignKeyConstraint(["school_id", "title_id"], ["library_titles.school_id", "library_titles.id"], name="fk_lc_title_school", ondelete="CASCADE"),
    )
    op.create_index("ix_library_copies_school_id", "library_copies", ["school_id"])

    op.create_table(
        "library_loans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("copy_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("borrower_type", sa.String(16), nullable=False),
        sa.Column("borrower_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("borrower_type IN ('student', 'staff')", name="ck_lib_loan_borrower"),
        sa.ForeignKeyConstraint(["school_id", "copy_id"], ["library_copies.school_id", "library_copies.id"], name="fk_ll_copy_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_library_loans_school_id", "library_loans", ["school_id"])

    op.create_table(
        "stock_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("category", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("total_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("school_id", "id", name="uq_stock_items_school_id_id"),
        sa.CheckConstraint("total_quantity >= 0", name="ck_stock_total_nonneg"),
    )
    op.create_index("ix_stock_items_school_id", "stock_items", ["school_id"])

    op.create_table(
        "stock_room_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("school_id", "item_id", "room_id", name="uq_stock_item_room"),
        sa.CheckConstraint("quantity >= 0", name="ck_stock_room_nonneg"),
        sa.ForeignKeyConstraint(["school_id", "item_id"], ["stock_items.school_id", "stock_items.id"], name="fk_sra_item_school", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["school_id", "room_id"], ["school_rooms.school_id", "school_rooms.id"], name="fk_sra_room_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_stock_room_allocations_school_id", "stock_room_allocations", ["school_id"])

    op.create_table(
        "stock_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("movement_type", sa.String(24), nullable=False),
        sa.Column("from_room_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("to_room_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("movement_type IN ('transfer', 'adjustment')", name="ck_stock_mov_type"),
        sa.ForeignKeyConstraint(["school_id", "item_id"], ["stock_items.school_id", "stock_items.id"], name="fk_sm_item_school", ondelete="CASCADE"),
    )
    op.create_index("ix_stock_movements_school_id", "stock_movements", ["school_id"])

    op.create_table(
        "school_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("asset_tag", sa.String(64), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_staff_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        sa.UniqueConstraint("school_id", "id", name="uq_school_assets_school_id_id"),
        sa.UniqueConstraint("school_id", "asset_tag", name="uq_school_assets_tag"),
        sa.CheckConstraint("status IN ('active', 'in_repair', 'retired')", name="ck_asset_status"),
    )
    op.create_index("ix_school_assets_school_id", "school_assets", ["school_id"])

    op.create_table(
        "asset_maintenance_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("issue", sa.String(300), nullable=False),
        sa.Column("resolution", sa.String(300), nullable=True),
        sa.Column("cost_paisa", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("repaired_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["school_id", "asset_id"], ["school_assets.school_id", "school_assets.id"], name="fk_aml_asset_school", ondelete="CASCADE"),
    )
    op.create_index("ix_asset_maintenance_logs_school_id", "asset_maintenance_logs", ["school_id"])

    for tbl in (
        "library_titles",
        "library_copies",
        "library_loans",
        "stock_items",
        "stock_room_allocations",
        "stock_movements",
        "school_assets",
        "asset_maintenance_logs",
    ):
        _enable_school_rls(tbl)


def downgrade() -> None:
    for tbl in (
        "asset_maintenance_logs",
        "school_assets",
        "stock_movements",
        "stock_room_allocations",
        "stock_items",
        "library_loans",
        "library_copies",
        "library_titles",
    ):
        op.drop_table(tbl)
