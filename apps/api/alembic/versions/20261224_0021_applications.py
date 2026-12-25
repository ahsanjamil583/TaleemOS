from alembic import op

revision = "20261224_0021"
down_revision = "20261224_0020"
tables = ('admission_forms', 'applications', 'application_documents')


def upgrade() -> None:
    op.execute("""CREATE TABLE admission_forms (
    school_id UUID NOT NULL, 
    version INTEGER NOT NULL, 
    definition JSONB NOT NULL, 
    PRIMARY KEY (school_id), 
    FOREIGN KEY(school_id) REFERENCES schools (id)
)""")
    op.execute("""CREATE TABLE applications (
    id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    reference UUID NOT NULL, 
    name VARCHAR NOT NULL, 
    phone VARCHAR NOT NULL, 
    consent BOOLEAN NOT NULL, 
    enquiry_id UUID, 
    definition JSONB NOT NULL, 
    answers JSONB NOT NULL, 
    review_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    assessment_at TIMESTAMP WITH TIME ZONE, 
    assessment_note VARCHAR, 
    request_id UUID, 
    student_id UUID, 
    admission_digest VARCHAR, 
    version INTEGER NOT NULL, 
    PRIMARY KEY (id), 
    UNIQUE (school_id, id), 
    UNIQUE (school_id, student_id), 
    FOREIGN KEY(school_id, student_id) REFERENCES students (school_id, id), 
    FOREIGN KEY(school_id, request_id) REFERENCES approval_requests (school_id, id), 
    FOREIGN KEY(school_id, enquiry_id) REFERENCES enquiries (school_id, id), 
    FOREIGN KEY(school_id) REFERENCES schools (id), 
    UNIQUE (reference), 
    FOREIGN KEY(reference) REFERENCES intake_receipts (id)
)""")
    op.execute("""CREATE INDEX ix_application_review ON applications (school_id, review_at)""")
    op.execute("""CREATE TABLE application_documents (
    id UUID NOT NULL, 
    school_id UUID NOT NULL, 
    application_id UUID NOT NULL, 
    label VARCHAR NOT NULL, 
    status VARCHAR NOT NULL, 
    storage_key VARCHAR, 
    content_type VARCHAR NOT NULL, 
    digest VARCHAR NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(school_id, application_id) REFERENCES applications (school_id, id)
)""")
    op.execute("""CREATE INDEX ix_application_documents ON application_documents (school_id, application_id)""")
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
