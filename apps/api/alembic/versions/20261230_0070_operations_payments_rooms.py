"""Track operational payments through cashbook decisions and allow campus rooms."""

import sqlalchemy as sa
from alembic import op

revision = "20261230_0070"
down_revision = "20261230_0069"
branch_labels = None
depends_on = None

TABLES = {
    "stock_movements": "ck_stock_mov_payment_status",
    "school_assets": "ck_asset_payment_status",
    "asset_maintenance_logs": "ck_aml_payment_status",
}
BASE = "'not_required', 'pending', 'paid', 'linked'"


def upgrade() -> None:
    op.add_column("school_rooms", sa.Column("campus_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_school_room_campus", "school_rooms", "campuses",
                          ["school_id", "campus_id"], ["school_id", "id"], ondelete="RESTRICT")
    updates = []
    for table, name in TABLES.items():
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table,
            f"payment_status IN ({BASE}, 'pending_approval', 'rejected', 'reversed')")
        op.execute(f"""UPDATE {table} o SET payment_status = c.status FROM cashbook_entries c
            WHERE o.school_id = c.school_id AND o.cashbook_entry_id = c.id AND c.status <> 'posted'""")
        op.create_index(f"ix_{table}_expense", table, ["school_id", "cashbook_entry_id"],
                        postgresql_where=sa.text("cashbook_entry_id IS NOT NULL"))
        updates.append(f"""UPDATE {table} SET payment_status =
            CASE WHEN NEW.status = 'posted' THEN 'paid' ELSE NEW.status END
            WHERE school_id = NEW.school_id AND cashbook_entry_id = NEW.id;""")
    op.execute(f"""CREATE FUNCTION sync_ops_payment() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN {' '.join(updates)} RETURN NEW; END; $$""")
    op.execute("""CREATE TRIGGER sync_ops_payment_status AFTER UPDATE OF status ON cashbook_entries
        FOR EACH ROW WHEN (NEW.entry_type = 'expense' AND OLD.status IS DISTINCT FROM NEW.status)
        EXECUTE FUNCTION sync_ops_payment()""")


def downgrade() -> None:
    op.execute("DROP TRIGGER sync_ops_payment_status ON cashbook_entries")
    op.execute("DROP FUNCTION sync_ops_payment()")
    for table, name in TABLES.items():
        op.drop_index(f"ix_{table}_expense", table_name=table)
        op.execute(f"UPDATE {table} SET payment_status = 'pending' WHERE payment_status NOT IN ({BASE})")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"payment_status IN ({BASE})")
    op.drop_constraint("fk_school_room_campus", "school_rooms", type_="foreignkey")
    op.drop_column("school_rooms", "campus_id")
