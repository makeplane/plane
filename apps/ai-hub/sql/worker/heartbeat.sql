-- $1 worker. No row: deleted.
UPDATE ai_workers SET last_seen_at = now() WHERE id = $1::text::uuid RETURNING state::text
