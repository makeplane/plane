-- $1 credential, $2 version, $3 protocol. No row: unknown or disabled.
UPDATE ai_workers
SET last_seen_at = now(), version = $2, protocol_version = $3
WHERE credential_hash = encode(sha256(convert_to($1::text, 'UTF8')), 'hex')
  AND state <> 'disabled'
RETURNING id::text
