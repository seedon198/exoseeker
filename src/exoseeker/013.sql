BEGIN IMMEDIATE;
-- Follow-up jobs are separate descendants. Pause and budget controls extend
-- to them without rewriting the immutable original campaign memberships.
CREATE VIEW IF NOT EXISTS managed_jobs AS
 SELECT campaign,job FROM campaign_jobs
 UNION ALL
 SELECT c.campaign,d.child FROM campaign_runs c JOIN dependencies d
 ON d.parent=c.run AND d.position=0 JOIN jobs j ON j.id=d.child
 WHERE j.stage='sensitivity';
PRAGMA user_version=13;
COMMIT;
