-- $1 job, $2 worker, $3 state, $4 output (JSON or empty), $5 error.
UPDATE ai_jobs
SET state = $3, output = NULLIF($4::text, '')::jsonb, error = $5, finished_at = now()
WHERE id = $1::text::uuid AND worker_id = $2::text::uuid AND state = 'running'
