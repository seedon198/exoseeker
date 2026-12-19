-- Widen the study type constraint, retaining all keys and file references.
-- Both copies and the swap commit together or roll back together.
BEGIN IMMEDIATE;
CREATE TABLE expanded_records(
    id TEXT PRIMARY KEY CHECK(length(id)=64),
    study TEXT NOT NULL CHECK(study IN ('pilot','paired','multi','single','prospective')),
    imported REAL NOT NULL, manifest TEXT NOT NULL, report TEXT NOT NULL);
INSERT INTO expanded_records SELECT id,study,imported,manifest,report FROM validation_records;
CREATE TABLE expanded_files(
    record TEXT NOT NULL REFERENCES expanded_records(id),
    name TEXT NOT NULL, digest TEXT NOT NULL CHECK(length(digest)=64),
    bytes INTEGER NOT NULL CHECK(bytes>0), PRIMARY KEY(record,name));
INSERT INTO expanded_files SELECT record,name,digest,bytes FROM validation_files;
DROP TABLE validation_files;
DROP TABLE validation_records;
ALTER TABLE expanded_records RENAME TO validation_records;
ALTER TABLE expanded_files RENAME TO validation_files;
CREATE INDEX validation_history ON validation_records(study,imported);
PRAGMA user_version=12;
COMMIT;
