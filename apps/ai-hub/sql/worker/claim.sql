-- Takes queued jobs up to the worker's free slots. $1 worker.
WITH me AS (
    SELECT id, GREATEST(
        slots - (SELECT count(*) FROM ai_jobs WHERE worker_id = $1::text::uuid AND state = 'running'), 0
    ) AS free
    FROM ai_workers
    WHERE id = $1::text::uuid AND state = 'active'
),
next AS (
    SELECT id
    FROM ai_jobs
    WHERE state = 'queued' AND (target_id IS NULL OR target_id = $1::text::uuid)
    ORDER BY created_at
    FOR UPDATE SKIP LOCKED
    LIMIT COALESCE((SELECT free FROM me), 0)
)
UPDATE ai_jobs job
SET state = 'running', worker_id = $1::text::uuid, attempts = attempts + 1, started_at = now()
FROM next
WHERE job.id = next.id
RETURNING job.id::text, job.kind::text, job.payload::text
