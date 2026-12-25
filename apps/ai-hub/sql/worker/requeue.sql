-- The worker $1 went away: its jobs go back, three attempts at most.
UPDATE ai_jobs
SET state = CASE WHEN attempts < 3 THEN 'queued' ELSE 'failed' END,
    error = CASE WHEN attempts < 3 THEN '' ELSE 'the worker disconnected' END,
    finished_at = CASE WHEN attempts < 3 THEN NULL ELSE now() END,
    worker_id = NULL
WHERE worker_id = $1::text::uuid AND state = 'running'
