-- A job meant for one server does not wait for it for ever.
UPDATE ai_jobs
SET state = 'failed', error = 'the server did not take the job', finished_at = now()
WHERE state = 'queued' AND target_id IS NOT NULL AND created_at < now() - interval '60 seconds'
