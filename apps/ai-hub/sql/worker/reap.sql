-- Running jobs nobody is working on any more, after a hub or a worker died.
UPDATE ai_jobs
SET state = CASE WHEN attempts < 3 THEN 'queued' ELSE 'failed' END,
    error = CASE WHEN attempts < 3 THEN '' ELSE 'the worker disconnected' END,
    finished_at = CASE WHEN attempts < 3 THEN NULL ELSE now() END,
    worker_id = NULL
WHERE state = 'running'
  AND NOT EXISTS (
    SELECT 1 FROM ai_workers worker
    WHERE worker.id = ai_jobs.worker_id AND worker.last_seen_at > now() - interval '30 seconds'
  )
