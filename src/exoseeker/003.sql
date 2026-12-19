BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS reviews(
    id INTEGER PRIMARY KEY,
    run TEXT NOT NULL REFERENCES runs(id),
    action TEXT NOT NULL CHECK(action IN
        ('unreviewed','shortlisted','rejected','ambiguous','follow_up','note')),
    note TEXT NOT NULL CHECK(length(note)<=4000),
    created REAL NOT NULL,
    CHECK(action NOT IN ('rejected','note') OR length(trim(note))>0)
);
CREATE INDEX IF NOT EXISTS review_history ON reviews(run,id);
CREATE TRIGGER IF NOT EXISTS keep_review_updates BEFORE UPDATE ON reviews
    BEGIN SELECT RAISE(ABORT,'Review history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS keep_review_deletes BEFORE DELETE ON reviews
    BEGIN SELECT RAISE(ABORT,'Review history is append-only'); END;
CREATE TABLE IF NOT EXISTS catalog_snapshots(
    id TEXT PRIMARY KEY, source TEXT NOT NULL, accessed REAL NOT NULL,
    provenance TEXT NOT NULL, records TEXT NOT NULL, error TEXT);
CREATE INDEX IF NOT EXISTS snapshot_history ON catalog_snapshots(source,accessed);
CREATE TABLE IF NOT EXISTS catalog_checks(
    id TEXT PRIMARY KEY, run TEXT NOT NULL REFERENCES runs(id),
    checked REAL NOT NULL, summary TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS catalog_history ON catalog_checks(run,checked);
CREATE TABLE IF NOT EXISTS analysis_evidence(
    digest TEXT PRIMARY KEY CHECK(length(digest)=64), algorithm TEXT NOT NULL,
    payload BLOB NOT NULL, imported REAL NOT NULL);
CREATE TABLE IF NOT EXISTS evidence_links(
    run TEXT NOT NULL REFERENCES runs(id), digest TEXT NOT NULL REFERENCES analysis_evidence(digest),
    agreement TEXT NOT NULL, PRIMARY KEY(run,digest));
PRAGMA user_version=3;
COMMIT;
