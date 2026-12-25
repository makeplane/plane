-- Takes the oldest job this worker may run now: a free slot, and for a model call a provider
-- that is on and under its limits. $1 worker. The gateway calls it until it returns nothing.
WITH me AS (
    SELECT id, slots - (SELECT count(*) FROM ai_jobs WHERE worker_id = $1::text::uuid AND state = 'running') AS free
    FROM ai_workers
    WHERE id = $1::text::uuid AND state = 'active'
),
next AS (
    SELECT job.id
    FROM ai_jobs job
    WHERE job.state = 'queued'
      AND (job.target_id IS NULL OR job.target_id = $1::text::uuid)
      AND EXISTS (SELECT 1 FROM me WHERE free > 0)
      AND (job.provider_id IS NULL OR EXISTS (
        SELECT 1 FROM ai_providers provider
        WHERE provider.id = job.provider_id
          AND provider.enabled
          AND (SELECT count(*) FROM ai_jobs other
               WHERE other.provider_id = provider.id AND other.state = 'running') < provider.max_concurrency
          AND (provider.requests_per_minute = 0 OR (
               SELECT count(*) FROM ai_jobs other
               WHERE other.provider_id = provider.id AND other.started_at > now() - interval '1 minute'
              ) < provider.requests_per_minute)
      ))
    ORDER BY job.created_at
    FOR UPDATE OF job SKIP LOCKED
    LIMIT 1
),
taken AS (
    UPDATE ai_jobs job
    SET state = 'running', worker_id = $1::text::uuid, attempts = attempts + 1, started_at = now()
    FROM next
    WHERE job.id = next.id
    RETURNING job.id, job.kind, job.payload, job.provider_id
)
SELECT taken.id::text, taken.kind::text, taken.payload::text,
       coalesce(provider.base_url::text, ''), coalesce(provider.api_key, '')
FROM taken
LEFT JOIN ai_providers provider ON provider.id = taken.provider_id
