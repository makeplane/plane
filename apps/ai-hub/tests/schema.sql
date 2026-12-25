-- The columns of domain_events the hub touches. A Django test runs the hub's queries against
-- the real table, so a change there cannot leave this copy behind unnoticed.
CREATE TABLE domain_events (
    id bigserial PRIMARY KEY,
    event_id uuid NOT NULL DEFAULT gen_random_uuid(),
    type text NOT NULL,
    workspace_id uuid NOT NULL,
    origin text NOT NULL DEFAULT 'ui',
    changed_fields text[] NOT NULL DEFAULT '{}',
    occurred_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz
);
