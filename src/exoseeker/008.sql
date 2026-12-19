BEGIN IMMEDIATE;
-- Separate namespace for synthetic development calibration. No links to detections.
CREATE TABLE IF NOT EXISTS calibration_heads(
    recipe TEXT PRIMARY KEY CHECK(length(recipe)=64),
    completed INTEGER NOT NULL CHECK(completed BETWEEN 0 AND 4638),
    digest TEXT NOT NULL CHECK(length(digest)=64),
    summary BLOB NOT NULL CHECK(length(summary) BETWEEN 1 AND 131072));
-- Slots -4, -3, -2 and -1 identify the recipe, freeze, baseline and final files.
CREATE TABLE IF NOT EXISTS calibration_files(
    recipe TEXT NOT NULL REFERENCES calibration_heads(recipe),
    slot INTEGER NOT NULL CHECK(slot BETWEEN -4 AND 4637),
    digest TEXT NOT NULL CHECK(length(digest)=64),
    payload BLOB NOT NULL CHECK(length(payload) BETWEEN 1 AND
        CASE WHEN slot<0 THEN 131072 ELSE 32768 END),
    PRIMARY KEY(recipe,slot)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS calibration_log(
    id INTEGER PRIMARY KEY, recipe TEXT NOT NULL REFERENCES calibration_heads(recipe),
    completed INTEGER NOT NULL CHECK(completed BETWEEN 0 AND 4638),
    digest TEXT NOT NULL CHECK(length(digest)=64),
    prefix TEXT NOT NULL CHECK(length(prefix)=64),
    imported REAL NOT NULL, UNIQUE(recipe,completed));
CREATE TRIGGER IF NOT EXISTS immutable_calibration_file BEFORE UPDATE ON calibration_files
    BEGIN SELECT RAISE(ABORT,'Calibration records are immutable'); END;
CREATE TRIGGER IF NOT EXISTS keep_calibration_file BEFORE DELETE ON calibration_files
    BEGIN SELECT RAISE(ABORT,'Calibration records are immutable'); END;
CREATE TRIGGER IF NOT EXISTS immutable_calibration_history BEFORE UPDATE ON calibration_log
    BEGIN SELECT RAISE(ABORT,'Calibration history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS keep_calibration_history BEFORE DELETE ON calibration_log
    BEGIN SELECT RAISE(ABORT,'Calibration history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS calibration_forward BEFORE UPDATE ON calibration_heads
    WHEN NEW.recipe != OLD.recipe OR NEW.completed <= OLD.completed
    BEGIN SELECT RAISE(ABORT,'Calibration progress must advance'); END;
PRAGMA user_version=8;
COMMIT;
