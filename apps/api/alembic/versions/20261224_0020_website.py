from alembic import op

revision = "20261224_0020"
down_revision = "20261224_0019"
tables = ('school_websites', 'enquiries', 'intake_receipts')


def upgrade() -> None:
    op.execute("""CREATE TABLE school_websites (
    school_id UUID NOT NULL, 
    draft JSONB NOT NULL, 
    published JSONB, 
    version INTEGER NOT NULL, 
    PRIMARY KEY (school_id), 
    FOREIGN KEY(school_id) REFERENCES schools (id)
)""")
    op.execute("""CREATE TABLE enquiries (
    id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    identity_key VARCHAR NOT NULL, 
    name VARCHAR NOT NULL, 
    phone VARCHAR NOT NULL, 
    consent BOOLEAN NOT NULL, 
    owner_id UUID, 
    follow_up DATE, 
    version INTEGER NOT NULL, 
    stage VARCHAR NOT NULL, 
    PRIMARY KEY (id), 
    UNIQUE (school_id, id), 
    UNIQUE (school_id, identity_key), 
    FOREIGN KEY(school_id, owner_id) REFERENCES memberships (school_id, id), 
    FOREIGN KEY(school_id) REFERENCES schools (id)
)""")
    op.execute("""CREATE INDEX ix_callback ON enquiries (school_id, owner_id, follow_up)""")
    op.execute("""CREATE TABLE intake_receipts (
    id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    actor VARCHAR NOT NULL, 
    origin VARCHAR, 
    key UUID NOT NULL, 
    operation VARCHAR NOT NULL, 
    digest VARCHAR NOT NULL, 
    enquiry_id UUID, 
    source VARCHAR NOT NULL, 
    message VARCHAR, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    UNIQUE (school_id, actor, operation, key), 
    FOREIGN KEY(school_id, enquiry_id) REFERENCES enquiries (school_id, id), 
    FOREIGN KEY(school_id) REFERENCES schools (id)
)""")
    op.execute("""CREATE INDEX ix_intake_rate ON intake_receipts (school_id, origin, created_at)""")
    op.execute("""CREATE INDEX ix_intake_enquiry ON intake_receipts (school_id, enquiry_id)""")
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
