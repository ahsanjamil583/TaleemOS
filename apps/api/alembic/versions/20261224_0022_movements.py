from alembic import op

revision = "20261224_0022"
down_revision = "20261224_0021"
tables = ('student_movements',)


def upgrade() -> None:
    op.execute("""CREATE TABLE student_movements (
    id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    student_id UUID NOT NULL, 
    from_id UUID NOT NULL, 
    to_id UUID, 
    effective_on DATE NOT NULL, 
    kind VARCHAR NOT NULL, 
    reason VARCHAR NOT NULL, 
    actor_id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    UNIQUE (school_id, student_id, effective_on), 
    UNIQUE (school_id, from_id, kind), 
    UNIQUE (school_id, to_id), 
    CHECK (kind IN ('transfer','withdrawal','graduation','readmission')), 
    FOREIGN KEY(school_id, student_id) REFERENCES students (school_id, id), 
    FOREIGN KEY(school_id, from_id) REFERENCES enrolments (school_id, id), 
    FOREIGN KEY(school_id, to_id) REFERENCES enrolments (school_id, id), 
    FOREIGN KEY(actor_id) REFERENCES users (id)
)""")
    op.execute("""CREATE INDEX ix_movement_register ON student_movements (school_id, kind, effective_on)""")
    for table in tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        scope = "school_id = nullif(current_setting('app.current_school_id', true), '')::uuid"
        op.execute(f"CREATE POLICY {table}_tenant ON {table} USING ({scope}) WITH CHECK ({scope})")
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON {table} TO taleemos_runtime")
        op.execute(f"REVOKE DELETE ON {table} FROM taleemos_runtime")


def downgrade() -> None:
    for table in reversed(tables):
        op.drop_table(table)
