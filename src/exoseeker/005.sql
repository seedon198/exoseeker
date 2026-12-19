BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS source_assets(
    digest TEXT PRIMARY KEY CHECK(length(digest)=64),
    product TEXT UNIQUE NOT NULL,
    bytes INTEGER NOT NULL CHECK(bytes>0),
    created REAL NOT NULL);
PRAGMA user_version=5;
COMMIT;
