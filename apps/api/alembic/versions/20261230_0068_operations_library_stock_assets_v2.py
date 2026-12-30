"""Operations v2: Library, Stock & Inventory, Supply Requests, and Asset Management.

Revision ID: 20261230_0068
Revises: 20261229_0067
Create Date: 2026-12-30 12:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "20261230_0068"
down_revision: str | None = "20261229_0067"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SAME_SCHOOL = "school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid"


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_tenant_isolation ON {table} USING ({SAME_SCHOOL}) WITH CHECK ({SAME_SCHOOL})"
    )


def upgrade() -> None:
    # --- 1. Library extensions ---
    op.add_column("library_titles", sa.Column("category", sa.String(64), nullable=False, server_default="general"))
    op.add_column("library_titles", sa.Column("publisher", sa.String(160), nullable=True))
    op.add_column("library_titles", sa.Column("edition", sa.String(64), nullable=True))
    op.add_column("library_titles", sa.Column("publication_year", sa.Integer(), nullable=True))
    op.add_column("library_titles", sa.Column("shelf_location", sa.String(80), nullable=True))
    op.add_column("library_titles", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("library_titles", sa.Column("status", sa.String(24), nullable=False, server_default="active"))
    op.create_check_constraint("ck_lib_title_status", "library_titles", "status IN ('active', 'archived')")

    op.drop_constraint("ck_lib_copy_status", "library_copies", type_="check")
    op.create_check_constraint(
        "ck_lib_copy_status",
        "library_copies",
        "status IN ('available', 'on_loan', 'damaged', 'lost', 'retired')",
    )
    op.add_column("library_copies", sa.Column("purchase_date", sa.Date(), nullable=True))
    op.add_column("library_copies", sa.Column("purchase_cost_paisa", sa.BigInteger(), nullable=True))
    op.add_column("library_copies", sa.Column("room_id", UUID(as_uuid=True), nullable=True))
    op.add_column("library_copies", sa.Column("shelf_location", sa.String(80), nullable=True))
    op.add_column("library_copies", sa.Column("condition", sa.String(24), nullable=False, server_default="good"))
    op.add_column("library_copies", sa.Column("condition_notes", sa.String(300), nullable=True))
    op.add_column(
        "library_copies",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_check_constraint(
        "ck_lib_copy_condition", "library_copies", "condition IN ('good', 'fair', 'damaged')"
    )

    op.create_unique_constraint("uq_library_loans_school_id_id", "library_loans", ["school_id", "id"])
    op.add_column(
        "library_loans",
        sa.Column("issued_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column(
        "library_loans",
        sa.Column("returned_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("library_loans", sa.Column("return_condition", sa.String(24), nullable=True))
    op.add_column("library_loans", sa.Column("return_remarks", sa.String(300), nullable=True))
    op.add_column("library_loans", sa.Column("renewal_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("library_loans", sa.Column("status", sa.String(24), nullable=False, server_default="active"))
    op.add_column("library_loans", sa.Column("last_reminder_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE library_loans SET status = 'returned' WHERE returned_at IS NOT NULL")
    op.create_check_constraint("ck_lib_loan_status", "library_loans", "status IN ('active', 'returned', 'lost')")
    op.execute(
        "CREATE UNIQUE INDEX uq_lib_loan_active_copy ON library_loans (school_id, copy_id) WHERE status = 'active'"
    )

    op.create_table(
        "library_loan_renewals",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("loan_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("previous_due_on", sa.Date(), nullable=False),
        sa.Column("new_due_on", sa.Date(), nullable=False),
        sa.Column("renewed_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("renewed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["school_id", "loan_id"], ["library_loans.school_id", "library_loans.id"],
            name="fk_llr_loan_school", ondelete="CASCADE",
        ),
    )
    _enable_rls("library_loan_renewals")

    op.create_table(
        "library_reminders",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("loan_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("recipient_type", sa.String(32), nullable=False),
        sa.Column("recipient_label", sa.String(160), nullable=False),
        sa.Column("channel", sa.String(24), nullable=False, server_default="in_app"),
        sa.Column("sent_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("message_preview", sa.String(300), nullable=False),
        sa.ForeignKeyConstraint(
            ["school_id", "loan_id"], ["library_loans.school_id", "library_loans.id"],
            name="fk_lrem_loan_school", ondelete="CASCADE",
        ),
    )
    _enable_rls("library_reminders")

    # --- 2. Stock & Inventory extensions ---
    op.add_column("stock_items", sa.Column("item_code", sa.String(64), nullable=True))
    op.add_column("stock_items", sa.Column("unit", sa.String(24), nullable=False, server_default="pieces"))
    op.add_column("stock_items", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("stock_items", sa.Column("min_stock_level", sa.Numeric(12, 3), nullable=False, server_default="0"))
    op.add_column("stock_items", sa.Column("unit_cost_paisa", sa.BigInteger(), nullable=True))
    op.add_column("stock_items", sa.Column("campus_id", UUID(as_uuid=True), nullable=True))
    op.add_column("stock_items", sa.Column("status", sa.String(24), nullable=False, server_default="active"))
    op.alter_column(
        "stock_items", "total_quantity",
        existing_type=sa.Integer(), type_=sa.Numeric(12, 3),
        postgresql_using="total_quantity::numeric(12,3)",
    )
    op.create_check_constraint("ck_stock_min_nonneg", "stock_items", "min_stock_level >= 0")
    op.create_check_constraint("ck_stock_item_status", "stock_items", "status IN ('active', 'archived')")
    op.execute(
        "CREATE UNIQUE INDEX uq_stock_items_code ON stock_items (school_id, item_code) WHERE item_code IS NOT NULL"
    )

    op.alter_column(
        "stock_room_allocations", "quantity",
        existing_type=sa.Integer(), type_=sa.Numeric(12, 3),
        postgresql_using="quantity::numeric(12,3)",
    )
    op.add_column("stock_room_allocations", sa.Column("min_stock_level", sa.Numeric(12, 3), nullable=True))

    op.create_unique_constraint("uq_stock_movements_school_id_id", "stock_movements", ["school_id", "id"])
    op.drop_constraint("ck_stock_mov_type", "stock_movements", type_="check")
    op.create_check_constraint(
        "ck_stock_mov_type",
        "stock_movements",
        "movement_type IN ('opening_balance', 'stock_in', 'stock_out', 'transfer', "
        "'consumption', 'damage', 'loss', 'adjustment', 'reversal')",
    )
    op.alter_column(
        "stock_movements", "quantity",
        existing_type=sa.Integer(), type_=sa.Numeric(12, 3),
        postgresql_using="quantity::numeric(12,3)",
    )
    op.add_column("stock_movements", sa.Column("reference_no", sa.String(64), nullable=True))
    op.add_column("stock_movements", sa.Column("previous_balance", sa.Numeric(12, 3), nullable=True))
    op.add_column("stock_movements", sa.Column("new_balance", sa.Numeric(12, 3), nullable=True))
    op.add_column("stock_movements", sa.Column("transaction_date", sa.Date(), nullable=True))
    op.add_column("stock_movements", sa.Column("source_type", sa.String(48), nullable=True))
    op.add_column("stock_movements", sa.Column("supplier", sa.String(160), nullable=True))
    op.add_column("stock_movements", sa.Column("unit_cost_paisa", sa.BigInteger(), nullable=True))
    op.add_column("stock_movements", sa.Column("recipient_staff_id", UUID(as_uuid=True), nullable=True))
    op.add_column("stock_movements", sa.Column("department_or_class", sa.String(120), nullable=True))
    op.add_column(
        "stock_movements",
        sa.Column("performed_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column(
        "stock_movements",
        sa.Column("approved_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("stock_movements", sa.Column("cashbook_entry_id", UUID(as_uuid=True), nullable=True))
    op.add_column("stock_movements", sa.Column("reversed_movement_id", UUID(as_uuid=True), nullable=True))

    op.create_table(
        "stock_adjustments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("item_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("room_id", UUID(as_uuid=True), nullable=False),
        sa.Column("recorded_qty", sa.Numeric(12, 3), nullable=False),
        sa.Column("counted_qty", sa.Numeric(12, 3), nullable=False),
        sa.Column("difference_qty", sa.Numeric(12, 3), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("remarks", sa.String(300), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("requested_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("decided_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.String(300), nullable=True),
        sa.Column("applied_movement_id", UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_stock_adj_status"),
        sa.ForeignKeyConstraint(
            ["school_id", "item_id"], ["stock_items.school_id", "stock_items.id"],
            name="fk_sa_item_school", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "room_id"], ["school_rooms.school_id", "school_rooms.id"],
            name="fk_sa_room_school", ondelete="RESTRICT",
        ),
    )
    _enable_rls("stock_adjustments")

    op.create_table(
        "supply_requests",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("requester_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requester_staff_id", UUID(as_uuid=True), nullable=True),
        sa.Column("campus_id", UUID(as_uuid=True), nullable=True),
        sa.Column("department_or_class", sa.String(120), nullable=False),
        sa.Column("required_date", sa.Date(), nullable=False),
        sa.Column("purpose", sa.String(300), nullable=False),
        sa.Column("remarks", sa.String(300), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="submitted"),
        sa.Column("reviewed_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_supply_requests_school_id_id"),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'partially_issued', 'issued', 'rejected', 'cancelled')",
            name="ck_supply_req_status",
        ),
    )
    _enable_rls("supply_requests")

    op.create_table(
        "supply_request_items",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("request_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("item_id", UUID(as_uuid=True), nullable=False),
        sa.Column("requested_qty", sa.Numeric(12, 3), nullable=False),
        sa.Column("issued_qty", sa.Numeric(12, 3), nullable=False, server_default="0"),
        sa.UniqueConstraint("school_id", "id", name="uq_supply_req_items_school_id_id"),
        sa.CheckConstraint("requested_qty > 0", name="ck_sri_req_pos"),
        sa.CheckConstraint("issued_qty >= 0 AND issued_qty <= requested_qty", name="ck_sri_issued_bounds"),
        sa.ForeignKeyConstraint(
            ["school_id", "request_id"], ["supply_requests.school_id", "supply_requests.id"],
            name="fk_sri_req_school", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "item_id"], ["stock_items.school_id", "stock_items.id"],
            name="fk_sri_item_school", ondelete="RESTRICT",
        ),
    )
    _enable_rls("supply_request_items")

    op.create_table(
        "supply_fulfilments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("request_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("request_item_id", UUID(as_uuid=True), nullable=False),
        sa.Column("room_id", UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 3), nullable=False),
        sa.Column("issued_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("movement_id", UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.String(300), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity > 0", name="ck_sf_qty_pos"),
        sa.ForeignKeyConstraint(
            ["school_id", "request_id"], ["supply_requests.school_id", "supply_requests.id"],
            name="fk_sf_req_school", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "request_item_id"], ["supply_request_items.school_id", "supply_request_items.id"],
            name="fk_sf_item_school", ondelete="CASCADE",
        ),
    )
    _enable_rls("supply_fulfilments")

    # --- 3. Asset extensions ---
    op.drop_constraint("ck_asset_status", "school_assets", type_="check")
    op.create_check_constraint(
        "ck_asset_status",
        "school_assets",
        "status IN ('active', 'in_repair', 'damaged', 'lost', 'retired', 'disposed')",
    )
    op.add_column("school_assets", sa.Column("category", sa.String(64), nullable=False, server_default="equipment"))
    op.add_column("school_assets", sa.Column("serial_number", sa.String(120), nullable=True))
    op.add_column("school_assets", sa.Column("brand", sa.String(80), nullable=True))
    op.add_column("school_assets", sa.Column("model", sa.String(80), nullable=True))
    op.add_column("school_assets", sa.Column("purchase_date", sa.Date(), nullable=True))
    op.add_column("school_assets", sa.Column("purchase_cost_paisa", sa.BigInteger(), nullable=True))
    op.add_column("school_assets", sa.Column("supplier", sa.String(160), nullable=True))
    op.add_column("school_assets", sa.Column("warranty_expiry", sa.Date(), nullable=True))
    op.add_column("school_assets", sa.Column("campus_id", UUID(as_uuid=True), nullable=True))
    op.add_column("school_assets", sa.Column("department", sa.String(120), nullable=True))
    op.add_column("school_assets", sa.Column("condition", sa.String(24), nullable=False, server_default="good"))
    op.add_column("school_assets", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("school_assets", sa.Column("cashbook_entry_id", UUID(as_uuid=True), nullable=True))
    op.add_column(
        "school_assets",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_check_constraint("ck_asset_condition", "school_assets", "condition IN ('good', 'fair', 'damaged')")

    op.add_column("asset_maintenance_logs", sa.Column("actual_cost_paisa", sa.BigInteger(), nullable=True))
    op.add_column("asset_maintenance_logs", sa.Column("estimated_cost_paisa", sa.BigInteger(), nullable=True))
    op.add_column("asset_maintenance_logs", sa.Column("repair_provider", sa.String(160), nullable=True))
    op.add_column("asset_maintenance_logs", sa.Column("expected_completion_date", sa.Date(), nullable=True))
    op.add_column("asset_maintenance_logs", sa.Column("report_date", sa.Date(), nullable=True))
    op.add_column(
        "asset_maintenance_logs",
        sa.Column("reported_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column(
        "asset_maintenance_logs",
        sa.Column("status", sa.String(24), nullable=False, server_default="reported"),
    )
    op.add_column("asset_maintenance_logs", sa.Column("cashbook_entry_id", UUID(as_uuid=True), nullable=True))
    op.execute("UPDATE asset_maintenance_logs SET status = 'completed' WHERE resolution IS NOT NULL")
    op.create_check_constraint(
        "ck_aml_status",
        "asset_maintenance_logs",
        "status IN ('reported', 'under_repair', 'completed', 'cancelled')",
    )

    op.create_table(
        "asset_history_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("asset_id", UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("event_type", sa.String(48), nullable=False),
        sa.Column("from_room_id", UUID(as_uuid=True), nullable=True),
        sa.Column("to_room_id", UUID(as_uuid=True), nullable=True),
        sa.Column("from_staff_id", UUID(as_uuid=True), nullable=True),
        sa.Column("to_staff_id", UUID(as_uuid=True), nullable=True),
        sa.Column("department", sa.String(120), nullable=True),
        sa.Column("reason", sa.String(300), nullable=True),
        sa.Column("actor_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["school_id", "asset_id"], ["school_assets.school_id", "school_assets.id"],
            name="fk_ahl_asset_school", ondelete="CASCADE",
        ),
    )
    _enable_rls("asset_history_logs")

    # --- 4. RBAC Permissions & Roles Backfill (safe, idempotent) ---
    role_perms = {
        "owner": [
            "library.read", "library.manage_catalogue", "library.issue", "library.return",
            "library.renew", "library.manage_losses", "library.manage_settings", "library.send_reminders",
            "inventory.read", "inventory.manage", "inventory.receive", "inventory.issue",
            "inventory.transfer", "inventory.adjust", "inventory.approve", "inventory.request",
            "assets.read", "assets.manage", "assets.assign", "assets.maintenance",
            "assets.retire", "assets.approve",
        ],
        "principal": [
            "library.read", "library.manage_catalogue", "library.issue", "library.return",
            "library.renew", "library.manage_losses", "library.manage_settings", "library.send_reminders",
            "inventory.read", "inventory.manage", "inventory.receive", "inventory.issue",
            "inventory.transfer", "inventory.adjust", "inventory.approve", "inventory.request",
            "assets.read", "assets.manage", "assets.assign", "assets.maintenance",
            "assets.retire", "assets.approve",
        ],
        "teacher": ["library.read", "inventory.request", "assets.read", "assets.maintenance"],
        "accountant": ["library.read", "inventory.read", "assets.read"],
    }
    for role_code, keys in role_perms.items():
        for perm in keys:
            op.execute(
                sa.text(
                    """
                    INSERT INTO role_permissions (id, school_id, role_id, permission_key)
                    SELECT gen_random_uuid(), r.school_id, r.id, :perm
                    FROM roles r
                    WHERE r.is_system = true AND r.code = :role_code
                      AND NOT EXISTS (
                          SELECT 1 FROM role_permissions rp
                          WHERE rp.school_id = r.school_id AND rp.role_id = r.id AND rp.permission_key = :perm
                      )
                    """
                ).bindparams(perm=perm, role_code=role_code)
            )

    new_roles = {
        "librarian": (
            "Librarian",
            [
                "campuses.read", "students.read", "staff.read",
                "library.read", "library.manage_catalogue", "library.issue",
                "library.return", "library.renew", "library.manage_losses", "library.send_reminders",
            ],
        ),
        "storekeeper": (
            "Storekeeper",
            [
                "campuses.read", "staff.read",
                "inventory.read", "inventory.manage", "inventory.receive",
                "inventory.issue", "inventory.transfer", "inventory.adjust",
                "assets.read", "assets.manage", "assets.assign", "assets.maintenance",
            ],
        ),
    }
    for code, (name, keys) in new_roles.items():
        op.execute(
            sa.text(
                """
                INSERT INTO roles (id, school_id, code, name, is_system)
                SELECT gen_random_uuid(), s.id, :code, :name, true
                FROM schools s
                WHERE NOT EXISTS (
                    SELECT 1 FROM roles r WHERE r.school_id = s.id AND r.code = :code
                )
                """
            ).bindparams(code=code, name=name)
        )
        for perm in keys:
            op.execute(
                sa.text(
                    """
                    INSERT INTO role_permissions (id, school_id, role_id, permission_key)
                    SELECT gen_random_uuid(), r.school_id, r.id, :perm
                    FROM roles r
                    WHERE r.is_system = true AND r.code = :code
                      AND NOT EXISTS (
                          SELECT 1 FROM role_permissions rp
                          WHERE rp.school_id = r.school_id AND rp.role_id = r.id AND rp.permission_key = :perm
                      )
                    """
                ).bindparams(code=code, perm=perm)
            )


def downgrade() -> None:
    op.drop_table("asset_history_logs")
    op.drop_constraint("ck_aml_status", "asset_maintenance_logs", type_="check")
    for col in (
        "cashbook_entry_id", "status", "reported_by_user_id", "report_date",
        "expected_completion_date", "repair_provider", "estimated_cost_paisa", "actual_cost_paisa",
    ):
        op.drop_column("asset_maintenance_logs", col)

    op.drop_constraint("ck_asset_condition", "school_assets", type_="check")
    for col in (
        "created_at", "cashbook_entry_id", "notes", "condition", "department", "campus_id",
        "warranty_expiry", "supplier", "purchase_cost_paisa", "purchase_date", "model",
        "brand", "serial_number", "category",
    ):
        op.drop_column("school_assets", col)
    op.drop_constraint("ck_asset_status", "school_assets", type_="check")
    op.create_check_constraint("ck_asset_status", "school_assets", "status IN ('active', 'in_repair', 'retired')")

    op.drop_table("supply_fulfilments")
    op.drop_table("supply_request_items")
    op.drop_table("supply_requests")
    op.drop_table("stock_adjustments")

    for col in (
        "reversed_movement_id", "cashbook_entry_id", "approved_by_user_id", "performed_by_user_id",
        "department_or_class", "recipient_staff_id", "unit_cost_paisa", "supplier", "source_type",
        "transaction_date", "new_balance", "previous_balance", "reference_no",
    ):
        op.drop_column("stock_movements", col)
    op.alter_column(
        "stock_movements", "quantity",
        existing_type=sa.Numeric(12, 3), type_=sa.Integer(), postgresql_using="quantity::integer",
    )
    op.drop_constraint("ck_stock_mov_type", "stock_movements", type_="check")
    op.create_check_constraint("ck_stock_mov_type", "stock_movements", "movement_type IN ('transfer', 'adjustment')")
    op.drop_constraint("uq_stock_movements_school_id_id", "stock_movements", type_="unique")

    op.drop_column("stock_room_allocations", "min_stock_level")
    op.alter_column(
        "stock_room_allocations", "quantity",
        existing_type=sa.Numeric(12, 3), type_=sa.Integer(), postgresql_using="quantity::integer",
    )

    op.execute("DROP INDEX IF EXISTS uq_stock_items_code")
    op.drop_constraint("ck_stock_item_status", "stock_items", type_="check")
    op.drop_constraint("ck_stock_min_nonneg", "stock_items", type_="check")
    op.alter_column(
        "stock_items", "total_quantity",
        existing_type=sa.Numeric(12, 3), type_=sa.Integer(), postgresql_using="total_quantity::integer",
    )
    for col in ("status", "campus_id", "unit_cost_paisa", "min_stock_level", "description", "unit", "item_code"):
        op.drop_column("stock_items", col)

    op.drop_table("library_reminders")
    op.drop_table("library_loan_renewals")
    op.execute("DROP INDEX IF EXISTS uq_lib_loan_active_copy")
    op.drop_constraint("ck_lib_loan_status", "library_loans", type_="check")
    for col in (
        "last_reminder_sent_at", "status", "renewal_count", "return_remarks",
        "return_condition", "returned_by_user_id", "issued_by_user_id",
    ):
        op.drop_column("library_loans", col)
    op.drop_constraint("uq_library_loans_school_id_id", "library_loans", type_="unique")

    op.drop_constraint("ck_lib_copy_condition", "library_copies", type_="check")
    for col in (
        "created_at", "condition_notes", "condition", "shelf_location",
        "room_id", "purchase_cost_paisa", "purchase_date",
    ):
        op.drop_column("library_copies", col)
    op.drop_constraint("ck_lib_copy_status", "library_copies", type_="check")
    op.create_check_constraint(
        "ck_lib_copy_status", "library_copies", "status IN ('available', 'on_loan', 'lost', 'retired')"
    )

    op.drop_constraint("ck_lib_title_status", "library_titles", type_="check")
    for col in ("status", "description", "shelf_location", "publication_year", "edition", "publisher", "category"):
        op.drop_column("library_titles", col)
