BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY CHECK(length(id)=64),
 tic INTEGER NOT NULL, stage TEXT NOT NULL, spec TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('queued','running','completed','retry_pending','quarantined','failed','cancelled')),
 created REAL NOT NULL, updated REAL NOT NULL, ready REAL NOT NULL DEFAULT 0,
 owner TEXT, expires REAL, failures INTEGER NOT NULL DEFAULT 0, error TEXT,
 digest TEXT, bytes INTEGER, CHECK(state!='completed' OR digest IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS runnable ON jobs(state,ready,created);
CREATE TABLE IF NOT EXISTS dependencies(
 child TEXT REFERENCES jobs, parent TEXT REFERENCES jobs, position INTEGER NOT NULL,
 PRIMARY KEY(child,parent), UNIQUE(child,position));
CREATE INDEX IF NOT EXISTS downstream ON dependencies(parent);
CREATE TABLE IF NOT EXISTS attempts(
 owner TEXT PRIMARY KEY, job TEXT NOT NULL REFERENCES jobs, started REAL NOT NULL,
 finished REAL, outcome TEXT, error TEXT, digest TEXT, environment TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS history ON attempts(job,started);
CREATE TABLE IF NOT EXISTS runs(
 id TEXT PRIMARY KEY REFERENCES jobs, manifest TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS results(
 job TEXT PRIMARY KEY REFERENCES jobs, comparison TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, time REAL NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
PRAGMA user_version=1;
COMMIT;
