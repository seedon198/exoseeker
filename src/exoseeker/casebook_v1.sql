CREATE TABLE casebook_v1(
 run TEXT NOT NULL REFERENCES runs(id),
 revision INTEGER NOT NULL CHECK(revision>=1),
 stage TEXT NOT NULL CHECK(stage IN
  ('detected','investigating','novelty_review','internal_review','drafting','inconclusive','false_positive')),
 note TEXT NOT NULL CHECK(length(note)<=2000 AND length(trim(note))>0),
 reference TEXT NOT NULL CHECK(length(reference)<=400),
 evidence_id TEXT NOT NULL CHECK(length(evidence_id)=64 AND evidence_id NOT GLOB '*[^a-f0-9]*'),
 created REAL NOT NULL CHECK(created>0),
 digest TEXT NOT NULL CHECK(length(digest)=64),
 PRIMARY KEY(run,revision));

CREATE TABLE casebook_v1_heads(
 run TEXT PRIMARY KEY NOT NULL, revision INTEGER NOT NULL, digest TEXT NOT NULL,
 FOREIGN KEY(run,revision) REFERENCES casebook_v1(run,revision));

CREATE TRIGGER casebook_v1_next BEFORE INSERT ON casebook_v1
 WHEN NEW.revision != 1 + COALESCE((SELECT MAX(revision) FROM casebook_v1 WHERE run=NEW.run),0)
 BEGIN SELECT RAISE(ABORT,'Append the next case revision'); END;

CREATE TRIGGER casebook_v1_head AFTER INSERT ON casebook_v1
 BEGIN
  INSERT INTO casebook_v1_heads VALUES(NEW.run,NEW.revision,NEW.digest)
   ON CONFLICT(run) DO UPDATE SET revision=NEW.revision,digest=NEW.digest;
 END;

CREATE TRIGGER casebook_v1_update BEFORE UPDATE ON casebook_v1
 BEGIN SELECT RAISE(ABORT,'Preserve case history'); END;

CREATE TRIGGER casebook_v1_delete BEFORE DELETE ON casebook_v1
 BEGIN SELECT RAISE(ABORT,'Preserve case history'); END;
