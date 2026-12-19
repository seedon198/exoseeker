BEGIN IMMEDIATE;
-- Isolated public metadata only. No analysis jobs or product authorizations.
CREATE TABLE IF NOT EXISTS caom_snapshots(
    tic INTEGER NOT NULL,
    digest TEXT NOT NULL CHECK(length(digest)=64),
    first_seen REAL NOT NULL,
    rows_json TEXT NOT NULL CHECK(length(rows_json)<=4194304),
    PRIMARY KEY(tic,digest)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS caom_versions(
    tic INTEGER NOT NULL,
    digest TEXT NOT NULL CHECK(length(digest)=64),
    sector INTEGER NOT NULL CHECK(sector BETWEEN 1 AND 9999),
    product TEXT NOT NULL,
    first_seen REAL NOT NULL,
    metadata TEXT NOT NULL CHECK(length(metadata)<=4096),
    PRIMARY KEY(tic,digest)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS caom_sector ON caom_versions(tic,sector,first_seen);
CREATE TABLE IF NOT EXISTS caom_history(
    id INTEGER PRIMARY KEY,
    tic INTEGER NOT NULL,
    changed REAL NOT NULL,
    digest TEXT NOT NULL,
    FOREIGN KEY(tic,digest) REFERENCES caom_snapshots(tic,digest));
CREATE INDEX IF NOT EXISTS caom_changes ON caom_history(tic,id);
CREATE TABLE IF NOT EXISTS caom_cursors(
    tic INTEGER PRIMARY KEY CHECK(tic BETWEEN 1 AND 9999999999999999),
    latest TEXT,
    success REAL,
    due REAL NOT NULL DEFAULT 0,
    page INTEGER NOT NULL DEFAULT 1 CHECK(page>=1),
    page_size INTEGER NOT NULL CHECK(page_size BETWEEN 1 AND 500),
    total INTEGER CHECK(total BETWEEN 0 AND 2000),
    failures INTEGER NOT NULL DEFAULT 0 CHECK(failures>=0),
    error TEXT,
    lease TEXT,
    expires REAL NOT NULL DEFAULT 0,
    FOREIGN KEY(tic,latest) REFERENCES caom_snapshots(tic,digest));
CREATE INDEX IF NOT EXISTS caom_due ON caom_cursors(due,tic);
CREATE TABLE IF NOT EXISTS caom_stage(
    tic INTEGER NOT NULL REFERENCES caom_cursors(tic),
    page INTEGER NOT NULL CHECK(page>=1),
    received REAL NOT NULL,
    digest TEXT NOT NULL CHECK(length(digest)=64),
    rows_json TEXT NOT NULL CHECK(length(rows_json)<=1048576),
    PRIMARY KEY(tic,page)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS caom_throttle(
    id INTEGER PRIMARY KEY CHECK(id=1),
    due REAL NOT NULL DEFAULT 0);
INSERT OR IGNORE INTO caom_throttle(id) VALUES(1);
CREATE TRIGGER IF NOT EXISTS immutable_caom_snapshot BEFORE UPDATE ON caom_snapshots
BEGIN SELECT RAISE(ABORT,'CAOM snapshots are immutable'); END;
CREATE TRIGGER IF NOT EXISTS keep_caom_snapshot BEFORE DELETE ON caom_snapshots
BEGIN SELECT RAISE(ABORT,'CAOM snapshots are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_caom_version BEFORE UPDATE ON caom_versions
BEGIN SELECT RAISE(ABORT,'CAOM product metadata is immutable'); END;
CREATE TRIGGER IF NOT EXISTS keep_caom_version BEFORE DELETE ON caom_versions
BEGIN SELECT RAISE(ABORT,'CAOM product metadata is immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_caom_history BEFORE UPDATE ON caom_history
BEGIN SELECT RAISE(ABORT,'CAOM history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS keep_caom_history BEFORE DELETE ON caom_history
BEGIN SELECT RAISE(ABORT,'CAOM history is append-only'); END;
PRAGMA user_version=10;
COMMIT;
