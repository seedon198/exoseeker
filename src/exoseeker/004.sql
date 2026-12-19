BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS run_diagnostics(
    run TEXT NOT NULL REFERENCES runs(id),
    job TEXT NOT NULL REFERENCES jobs(id),
    PRIMARY KEY(run,job));
PRAGMA user_version=4;
COMMIT;
