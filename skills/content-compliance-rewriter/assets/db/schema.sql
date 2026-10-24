-- 内容合规语料库（SQLite）schema v2
-- 一个 .db 文件 = 一个内容风格库；路径由使用者在 --db 中指定。

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rules (
    id           TEXT PRIMARY KEY,
    category     TEXT NOT NULL,
    severity     INTEGER NOT NULL DEFAULT 2,
    pattern      TEXT NOT NULL,
    type         TEXT NOT NULL DEFAULT 'literal',
    strategy     TEXT NOT NULL DEFAULT 'replace',
    replacement  TEXT NOT NULL DEFAULT '',
    alternatives TEXT NOT NULL DEFAULT '[]',
    styles       TEXT NOT NULL DEFAULT '{}',
    variants     TEXT NOT NULL DEFAULT '[]',
    profiles     TEXT NOT NULL DEFAULT '[]',
    priority     INTEGER NOT NULL DEFAULT 50,
    enabled      INTEGER NOT NULL DEFAULT 1,
    word_boundary INTEGER,
    note         TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS whitelist (
    id       TEXT PRIMARY KEY,
    pattern  TEXT NOT NULL,
    type     TEXT NOT NULL DEFAULT 'literal',
    reason   TEXT NOT NULL DEFAULT '',
    profiles TEXT NOT NULL DEFAULT '[]',
    enabled  INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_rules_category ON rules(category);
CREATE INDEX IF NOT EXISTS idx_rules_enabled ON rules(enabled);

PRAGMA user_version = 2;
