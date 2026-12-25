-- Spends a join token. $1 token, $2 new credential, $3 version, $4 protocol.
UPDATE ai_workers
SET state = 'active',
    credential_hash = encode(sha256(convert_to($2::text, 'UTF8')), 'hex'),
    join_token_hash = NULL,
    join_expires_at = NULL,
    version = $3,
    protocol_version = $4
WHERE join_token_hash = encode(sha256(convert_to($1::text, 'UTF8')), 'hex')
  AND state = 'pending'
  AND join_expires_at > now()
RETURNING id::text
