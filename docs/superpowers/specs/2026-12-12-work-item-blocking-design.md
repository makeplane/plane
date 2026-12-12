# Work item blocking (hard lock)

Approved by the product owner on 2026-12-12 (approach 2 of: warn only / hard lock / hard lock with admin override).

## Why

"Blocked by" must hold the waiting work item back. The guard added in `423bc1c95` read the relation backwards: it
stopped the blocker and let the waiting item start.

## Model

`IssueRelation(relation_type="blocked_by")`: `issue` is the waiting item, `related_issue` is its blocker. The write
and read paths already agree on this, so no data migration is needed.

## Rules

- While any blocker is open, the waiting item cannot enter a `started` or `completed` state. Cancelling, backlog and
  unstarted stay free. Moving within the group it is already in stays free (In Progress to In Review).
- A blocker is open unless its state group is `completed` or `cancelled`, or it is deleted.
- A new blocking relation is refused (HTTP 400, nothing saved) when it is a self-block, closes a cycle of any length,
  or the two items already have another relation. Re-adding an existing one is a no-op.
- `GET /api/workspaces/<slug>/blocked-work-items/` lists both sides of every open block, keyed by work item
  (`blocked_by`, `blocking`), for items in projects the user belongs to. Blockers from other projects are not named.
- Cards, list rows and the spreadsheet show an icon for each side, naming the items on hover (a card is already a
  link); the work item page and side panel link to each blocker.
- A board card puts these beside the identifier, from the right edge inwards: progress ring, running timer, blocking.
- Without the `task_blocking` plan feature there is no lock and no mark. No new feature flag.

## Not included

- Auto-close automation is not gated.
- Calendar and timeline layouts show no mark.
- Items already moved under the old rule stay where they are.
