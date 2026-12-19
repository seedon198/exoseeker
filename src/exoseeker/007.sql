BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS observations_health(
    slot INTEGER PRIMARY KEY,
    recorded REAL NOT NULL, instance TEXT NOT NULL, state TEXT NOT NULL,
    completed INTEGER NOT NULL, failed INTEGER NOT NULL, expired INTEGER NOT NULL,
    rss INTEGER NOT NULL, free INTEGER NOT NULL, memory REAL NOT NULL,
    cpu REAL NOT NULL, received INTEGER, sent INTEGER);
CREATE TABLE IF NOT EXISTS integrity_runs(
    id INTEGER PRIMARY KEY, checked REAL NOT NULL, bad INTEGER NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS validation_records(
    id TEXT PRIMARY KEY CHECK(length(id)=64),
    study TEXT NOT NULL CHECK(study IN ('pilot','paired')),
    imported REAL NOT NULL, manifest TEXT NOT NULL, report TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS validation_history ON validation_records(study,imported);
CREATE TABLE IF NOT EXISTS validation_files(
    record TEXT NOT NULL REFERENCES validation_records(id),
    name TEXT NOT NULL, digest TEXT NOT NULL CHECK(length(digest)=64),
    bytes INTEGER NOT NULL CHECK(bytes>0), PRIMARY KEY(record,name));
PRAGMA user_version=7;
COMMIT;
