-- Private notes (safe to run more than once)
CREATE TABLE IF NOT EXISTS notes (
    id           VARCHAR PRIMARY KEY,
    subject_type VARCHAR NOT NULL,
    subject_id   VARCHAR NOT NULL,
    org_id       VARCHAR,
    author_id    VARCHAR NOT NULL,
    author_name  VARCHAR NOT NULL DEFAULT '',
    body         TEXT    NOT NULL,
    pinned       BOOLEAN NOT NULL DEFAULT FALSE,
    created_at   VARCHAR NOT NULL,
    updated_at   VARCHAR NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_notes_subject_id ON notes (subject_id);
CREATE INDEX IF NOT EXISTS ix_notes_org_id     ON notes (org_id);
