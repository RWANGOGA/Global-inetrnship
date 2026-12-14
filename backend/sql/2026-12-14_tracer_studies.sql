-- Tracer studies: two new tables (safe to run more than once)
CREATE TABLE IF NOT EXISTS tracer_studies (
    id               VARCHAR PRIMARY KEY,
    title            VARCHAR NOT NULL,
    description      TEXT    NOT NULL DEFAULT '',
    graduation_years JSON    NOT NULL DEFAULT '[]',
    courses          JSON    NOT NULL DEFAULT '[]',
    status           VARCHAR NOT NULL DEFAULT 'draft',
    closes_at        VARCHAR,
    created_by       VARCHAR NOT NULL,
    created_at       VARCHAR NOT NULL,
    opened_at        VARCHAR
);

CREATE TABLE IF NOT EXISTS tracer_responses (
    id                  VARCHAR PRIMARY KEY,
    study_id            VARCHAR NOT NULL REFERENCES tracer_studies(id),
    user_id             VARCHAR NOT NULL,
    course              VARCHAR NOT NULL DEFAULT '',
    graduation_year     VARCHAR NOT NULL DEFAULT '',
    employment_status   VARCHAR NOT NULL,
    employer_name       VARCHAR NOT NULL DEFAULT '',
    sector              VARCHAR NOT NULL DEFAULT '',
    job_title           VARCHAR NOT NULL DEFAULT '',
    salary_band         VARCHAR NOT NULL DEFAULT '',
    months_to_first_job INTEGER,
    related_to_course   VARCHAR NOT NULL DEFAULT '',
    internship_rating   INTEGER,
    skills_gaps         TEXT    NOT NULL DEFAULT '',
    comments            TEXT    NOT NULL DEFAULT '',
    submitted_at        VARCHAR NOT NULL,
    updated_at          VARCHAR NOT NULL,
    CONSTRAINT uq_tracer_response UNIQUE (study_id, user_id)
);

CREATE INDEX IF NOT EXISTS ix_tracer_responses_study_id ON tracer_responses (study_id);
CREATE INDEX IF NOT EXISTS ix_tracer_responses_user_id  ON tracer_responses (user_id);

-- Check: should list both tables
SELECT table_name FROM information_schema.tables
WHERE table_name IN ('tracer_studies', 'tracer_responses') ORDER BY table_name;
