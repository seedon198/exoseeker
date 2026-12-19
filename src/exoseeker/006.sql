BEGIN IMMEDIATE;
-- Development signals only. Group membership is a projection of append-only moves.
CREATE TABLE IF NOT EXISTS signal_detections(
    id TEXT PRIMARY KEY CHECK(length(id)=64),
    tic INTEGER NOT NULL, algorithm TEXT NOT NULL CHECK(algorithm IN ('BLS','TLS')),
    curve TEXT NOT NULL CHECK(length(curve)=64), record TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS signal_host ON signal_detections(tic);
CREATE TABLE IF NOT EXISTS signal_origins(
    run TEXT NOT NULL REFERENCES runs(id),
    source TEXT NOT NULL CHECK(length(source)=64),
    detection TEXT NOT NULL REFERENCES signal_detections(id),
    PRIMARY KEY(run,source));
CREATE INDEX IF NOT EXISTS signal_sources ON signal_origins(detection);
CREATE TABLE IF NOT EXISTS signal_pairs(
    first TEXT NOT NULL REFERENCES signal_detections(id),
    second TEXT NOT NULL REFERENCES signal_detections(id),
    kind TEXT NOT NULL, detail TEXT NOT NULL, CHECK(first<second),
    PRIMARY KEY(first,second));
CREATE TABLE IF NOT EXISTS signal_groups(
    id TEXT PRIMARY KEY, tic INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS signal_actions(
    id INTEGER PRIMARY KEY,
    action TEXT NOT NULL CHECK(action IN ('seed','associate','merge','split')),
    src TEXT REFERENCES signal_groups(id),
    dst TEXT NOT NULL REFERENCES signal_groups(id),
    reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 2000),
    rule TEXT NOT NULL, created REAL NOT NULL,
    CHECK((src IS NULL)=(action IN ('seed','associate'))),
    CHECK(src IS NULL OR src!=dst));
CREATE TABLE IF NOT EXISTS signal_membership(
    action INTEGER NOT NULL REFERENCES signal_actions(id),
    detection TEXT NOT NULL REFERENCES signal_detections(id),
    PRIMARY KEY(action,detection));
CREATE INDEX IF NOT EXISTS signal_latest ON signal_membership(detection,action DESC);
CREATE VIEW IF NOT EXISTS signal_current AS
    SELECT m.detection,a.dst AS group_id FROM signal_membership m
    JOIN signal_actions a ON a.id=m.action
    WHERE m.action=(SELECT max(p.action) FROM signal_membership p
                    WHERE p.detection=m.detection);
CREATE TRIGGER IF NOT EXISTS signal_action_no_update BEFORE UPDATE ON signal_actions
    BEGIN SELECT RAISE(ABORT,'Signal actions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS signal_action_no_delete BEFORE DELETE ON signal_actions
    BEGIN SELECT RAISE(ABORT,'Signal actions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS signal_membership_no_update BEFORE UPDATE ON signal_membership
    BEGIN SELECT RAISE(ABORT,'Signal membership history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS signal_membership_no_delete BEFORE DELETE ON signal_membership
    BEGIN SELECT RAISE(ABORT,'Signal membership history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS signal_membership_check BEFORE INSERT ON signal_membership
    WHEN NOT EXISTS (
      SELECT 1 FROM signal_actions a JOIN signal_groups g ON g.id=a.dst
      JOIN signal_detections d ON d.tic=g.tic AND d.id=NEW.detection
      WHERE a.id=NEW.action AND a.id=(SELECT max(id) FROM signal_actions)
        AND a.src IS (SELECT group_id FROM signal_current WHERE detection=NEW.detection))
    BEGIN SELECT RAISE(ABORT,'Invalid signal move'); END;
PRAGMA user_version=6;
COMMIT;
