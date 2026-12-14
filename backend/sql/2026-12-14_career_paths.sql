-- Career guides (safe to run more than once). The 10 starter guides are added
-- by the server on its next start when this table is empty.
CREATE TABLE IF NOT EXISTS career_paths (
    id          VARCHAR PRIMARY KEY,
    title       VARCHAR NOT NULL,
    summary     TEXT    NOT NULL DEFAULT '',
    courses     JSON    NOT NULL DEFAULT '[]',
    skills      JSON    NOT NULL DEFAULT '[]',
    roles       JSON    NOT NULL DEFAULT '[]',
    sectors     JSON    NOT NULL DEFAULT '[]',
    steps       JSON    NOT NULL DEFAULT '[]',
    published   BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_by  VARCHAR NOT NULL DEFAULT 'system',
    created_at  VARCHAR NOT NULL,
    updated_at  VARCHAR NOT NULL
);
