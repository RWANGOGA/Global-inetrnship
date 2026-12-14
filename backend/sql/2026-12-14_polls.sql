-- Polls (safe to run more than once)
CREATE TABLE IF NOT EXISTS polls (
    id                VARCHAR PRIMARY KEY,
    question          VARCHAR NOT NULL,
    options           JSON    NOT NULL DEFAULT '[]',
    audience_roles    JSON    NOT NULL DEFAULT '[]',
    courses           JSON    NOT NULL DEFAULT '[]',
    status            VARCHAR NOT NULL DEFAULT 'open',
    closes_at         VARCHAR,
    results_to_voters BOOLEAN NOT NULL DEFAULT TRUE,
    created_by        VARCHAR NOT NULL,
    created_at        VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS poll_votes (
    id         VARCHAR PRIMARY KEY,
    poll_id    VARCHAR NOT NULL REFERENCES polls(id),
    user_id    VARCHAR NOT NULL,
    option_id  VARCHAR NOT NULL,
    role       VARCHAR NOT NULL DEFAULT '',
    course     VARCHAR NOT NULL DEFAULT '',
    created_at VARCHAR NOT NULL,
    CONSTRAINT uq_poll_vote UNIQUE (poll_id, user_id)
);
CREATE INDEX IF NOT EXISTS ix_poll_votes_poll_id ON poll_votes (poll_id);
CREATE INDEX IF NOT EXISTS ix_poll_votes_user_id ON poll_votes (user_id);
