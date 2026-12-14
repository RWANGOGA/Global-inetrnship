-- AI interviews (safe to run more than once)
ALTER TABLE interviews ADD COLUMN IF NOT EXISTS kind           VARCHAR DEFAULT 'human';
ALTER TABLE interviews ADD COLUMN IF NOT EXISTS deadline       VARCHAR;
ALTER TABLE interviews ADD COLUMN IF NOT EXISTS questions      JSON    DEFAULT '[]';
ALTER TABLE interviews ADD COLUMN IF NOT EXISTS criteria       JSON    DEFAULT '[]';
ALTER TABLE interviews ADD COLUMN IF NOT EXISTS answer_seconds INTEGER DEFAULT 120;
ALTER TABLE interviews ADD COLUMN IF NOT EXISTS report         JSON    DEFAULT '{}';
ALTER TABLE interviews ADD COLUMN IF NOT EXISTS started_at     VARCHAR;
ALTER TABLE interviews ADD COLUMN IF NOT EXISTS completed_at   VARCHAR;

CREATE TABLE IF NOT EXISTS interview_answers (
    id                 VARCHAR PRIMARY KEY,
    interview_id       VARCHAR NOT NULL REFERENCES interviews(id),
    q_index            INTEGER NOT NULL,
    is_follow_up       BOOLEAN NOT NULL DEFAULT FALSE,
    question           TEXT    NOT NULL,
    answer             TEXT    NOT NULL DEFAULT '',
    mode               VARCHAR NOT NULL DEFAULT 'typed',
    audio              BYTEA,
    audio_type         VARCHAR NOT NULL DEFAULT '',
    seconds            INTEGER NOT NULL DEFAULT 0,
    signals            JSON    NOT NULL DEFAULT '{}',
    follow_up_question TEXT    NOT NULL DEFAULT '',
    created_at         VARCHAR NOT NULL,
    CONSTRAINT uq_interview_answer UNIQUE (interview_id, q_index, is_follow_up)
);
CREATE INDEX IF NOT EXISTS ix_interview_answers_interview_id ON interview_answers (interview_id);

CREATE TABLE IF NOT EXISTS speech_cache (
    key          VARCHAR PRIMARY KEY,
    audio        BYTEA   NOT NULL,
    content_type VARCHAR NOT NULL DEFAULT 'audio/wav',
    created_at   VARCHAR NOT NULL
);
