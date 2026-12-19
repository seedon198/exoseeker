BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS inventory (
    tic INTEGER NOT NULL, fingerprint TEXT NOT NULL, checked REAL NOT NULL,
    records TEXT NOT NULL, PRIMARY KEY(tic, fingerprint));
CREATE TABLE IF NOT EXISTS cursors (
    tic INTEGER PRIMARY KEY, latest TEXT, success REAL, due REAL NOT NULL,
    failures INTEGER NOT NULL DEFAULT 0, error TEXT,
    FOREIGN KEY(tic,latest) REFERENCES inventory(tic,fingerprint));
PRAGMA user_version=2;
COMMIT;
