-- The columns of ai_workers and ai_jobs the hub touches, with the same defaults. A Django test
-- runs the hub's queries against the real tables, so a change there is not missed.
CREATE TABLE ai_workers (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name varchar(80) NOT NULL,
    state varchar(12) NOT NULL DEFAULT 'pending',
    slots smallint NOT NULL DEFAULT 4,
    version varchar(32) NOT NULL DEFAULT '',
    protocol_version smallint NOT NULL DEFAULT 0,
    builtin boolean NOT NULL DEFAULT false,
    join_token_hash varchar(64) UNIQUE,
    join_expires_at timestamptz,
    credential_hash varchar(64) UNIQUE,
    last_seen_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE ai_providers (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name varchar(80) NOT NULL DEFAULT 'p',
    base_url varchar(500) NOT NULL,
    api_key text NOT NULL DEFAULT '',
    enabled boolean NOT NULL DEFAULT true,
    max_concurrency smallint NOT NULL DEFAULT 8,
    requests_per_minute integer NOT NULL DEFAULT 0
);
CREATE TABLE ai_jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind varchar(32) NOT NULL,
    state varchar(8) NOT NULL DEFAULT 'queued',
    payload jsonb NOT NULL DEFAULT '{}',
    output jsonb,
    error text NOT NULL DEFAULT '',
    worker_id uuid REFERENCES ai_workers (id),
    target_id uuid REFERENCES ai_workers (id),
    provider_id uuid REFERENCES ai_providers (id),
    workspace_id uuid,
    priority smallint NOT NULL DEFAULT 0,
    background boolean NOT NULL DEFAULT false,
    attempts smallint NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    finished_at timestamptz
);
CREATE TABLE ai_quota_settings (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    congestion_policy varchar(8) NOT NULL DEFAULT 'fair',
    workspace_concurrency smallint NOT NULL DEFAULT 4,
    created_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz
);
