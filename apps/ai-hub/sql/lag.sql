SELECT COALESCE(EXTRACT(EPOCH FROM now() - min(occurred_at)), 0)::float8
FROM domain_events
WHERE published_at IS NULL
