-- The worker that ships with the installation. $1 new credential, $2 version, $3 protocol.
INSERT INTO ai_workers (name, state, builtin, credential_hash, version, protocol_version)
VALUES ('built-in', 'active', true, encode(sha256(convert_to($1::text, 'UTF8')), 'hex'), $2, $3)
RETURNING id::text
