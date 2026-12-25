-- Queued jobs that will never be taken: one meant for a server that did not come for it, and
-- calls to a provider that has been switched off.
UPDATE ai_jobs job
SET state = 'failed',
    error = CASE WHEN job.target_id IS NOT NULL THEN 'the server did not take the job'
                 ELSE 'the provider is switched off' END,
    finished_at = now()
WHERE job.state = 'queued'
  AND (
    (job.target_id IS NOT NULL AND job.created_at < now() - interval '60 seconds')
    OR EXISTS (SELECT 1 FROM ai_providers provider WHERE provider.id = job.provider_id AND NOT provider.enabled)
  )
