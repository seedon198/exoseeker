BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS campaigns(
 id TEXT PRIMARY KEY CHECK(length(id)=64), name TEXT NOT NULL, version INTEGER NOT NULL,
 plan TEXT NOT NULL, created REAL NOT NULL, UNIQUE(name,version));
CREATE TABLE IF NOT EXISTS campaign_actions(
 id INTEGER PRIMARY KEY, campaign TEXT NOT NULL REFERENCES campaigns(id),
 state TEXT NOT NULL CHECK(state IN ('paused','active','retired')), reason TEXT NOT NULL,
 recorded REAL NOT NULL);
CREATE INDEX IF NOT EXISTS campaign_lookup ON campaign_actions(campaign,id);
CREATE VIEW IF NOT EXISTS current_campaigns AS
 SELECT c.*,a.state,a.id AS revision,a.recorded FROM campaigns c JOIN campaign_actions a
 ON a.id=(SELECT max(id) FROM campaign_actions WHERE campaign=c.id);
CREATE TABLE IF NOT EXISTS campaign_targets(
 campaign TEXT NOT NULL REFERENCES campaigns(id), tic INTEGER NOT NULL,
 priority INTEGER NOT NULL, last_turn REAL, next_step INTEGER NOT NULL DEFAULT 0,
 checked TEXT, detail TEXT, PRIMARY KEY(campaign,tic));
CREATE TABLE IF NOT EXISTS campaign_runs(
 campaign TEXT NOT NULL, tic INTEGER NOT NULL, step INTEGER NOT NULL,
 run TEXT NOT NULL REFERENCES runs(id), snapshot TEXT NOT NULL, admitted REAL NOT NULL,
 PRIMARY KEY(campaign,tic,step), UNIQUE(campaign,run),
 FOREIGN KEY(campaign,tic) REFERENCES campaign_targets(campaign,tic),
 FOREIGN KEY(tic,snapshot) REFERENCES caom_snapshots(tic,digest));
CREATE TABLE IF NOT EXISTS campaign_jobs(
 campaign TEXT NOT NULL, run TEXT NOT NULL, job TEXT NOT NULL REFERENCES jobs(id),
 PRIMARY KEY(campaign,run,job), FOREIGN KEY(campaign,run) REFERENCES campaign_runs(campaign,run));
CREATE INDEX IF NOT EXISTS campaign_jobs_by_stage ON campaign_jobs(job);
CREATE TRIGGER IF NOT EXISTS freeze_campaign BEFORE UPDATE ON campaigns
 BEGIN SELECT RAISE(ABORT,'Register a new campaign version'); END;
CREATE TRIGGER IF NOT EXISTS keep_campaign BEFORE DELETE ON campaigns
 BEGIN SELECT RAISE(ABORT,'Preserve campaign history'); END;
CREATE TRIGGER IF NOT EXISTS keep_actions BEFORE DELETE ON campaign_actions
 BEGIN SELECT RAISE(ABORT,'Preserve campaign history'); END;
CREATE TRIGGER IF NOT EXISTS freeze_actions BEFORE UPDATE ON campaign_actions
 BEGIN SELECT RAISE(ABORT,'Append a new campaign action'); END;
CREATE TRIGGER IF NOT EXISTS freeze_campaign_runs BEFORE UPDATE ON campaign_runs
 BEGIN SELECT RAISE(ABORT,'Preserve run provenance'); END;
CREATE TRIGGER IF NOT EXISTS keep_campaign_runs BEFORE DELETE ON campaign_runs
 BEGIN SELECT RAISE(ABORT,'Preserve run provenance'); END;
CREATE TRIGGER IF NOT EXISTS freeze_campaign_jobs BEFORE UPDATE ON campaign_jobs
 BEGIN SELECT RAISE(ABORT,'Preserve job membership'); END;
CREATE TRIGGER IF NOT EXISTS keep_campaign_jobs BEFORE DELETE ON campaign_jobs
 BEGIN SELECT RAISE(ABORT,'Preserve job membership'); END;
CREATE TRIGGER IF NOT EXISTS freeze_target_identity BEFORE UPDATE OF campaign,tic,priority ON campaign_targets
 BEGIN SELECT RAISE(ABORT,'Preserve target identity'); END;
CREATE TRIGGER IF NOT EXISTS keep_target BEFORE DELETE ON campaign_targets
 BEGIN SELECT RAISE(ABORT,'Preserve target identity'); END;
PRAGMA user_version=11;
COMMIT;
