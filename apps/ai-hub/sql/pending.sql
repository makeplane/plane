-- The oldest undelivered events of the partitions this hub owns.
-- $1: the partitions, $2: the partition count.
-- "wanted" marks the ones the workflow engine must hear of: a work item whose state changed,
-- not by the engine itself, and not so long ago that nobody is waiting any more.
SELECT id,
       event_id::text,
       (type = 'work_item.updated'
        AND 'state_id' = ANY (changed_fields)
        AND origin <> 'automation'
        AND occurred_at > now() - interval '24 hours') AS wanted
FROM domain_events
WHERE published_at IS NULL
  AND ((hashtext(workspace_id::text)::bigint + 2147483648) % $2::int)::int = ANY ($1::int[])
ORDER BY id
LIMIT 200
