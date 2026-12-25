UPDATE domain_events SET published_at = now() WHERE id = ANY ($1::bigint[])
