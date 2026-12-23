# Workspace Access Gate: 14-Day Trial and Lockout

Date: 2026-12-22
Status: Draft for approval
Scope: Part 1 of 4 (see "Project split"). Parts 2 to 4 are designed separately.

## Intent

Every workspace gets a 14-day trial with all system features, counted from the day this change is released. After that, a workspace that has never paid is locked completely. A paid workspace keeps the features of its plan. A workspace whose paid subscription has ended falls back to the free plan, as it does today.

The business goal is simple: a team gets a fair chance to try everything, then pays to keep working.

## Goals

- Trial: every workspace has 14 days of access to all active feature flags, with no numeric limits.
- Lockout: a workspace that is past its trial and has never had a paid subscription cannot use the workspace. Its data is kept.
- Paid: a workspace with an active paid subscription uses the features and limits of its plan.
- Expired paid: a workspace whose paid subscription has ended uses the free plan, which is the current behaviour.
- The lockout must be enforced by the backend, not only by the web UI.
- The gate can be switched off by a single setting, so it can be disabled quickly in production.

## Non-goals

- No change to plan pricing, payment gateways, or invoices.
- No admin-panel screens for plans or configuration. Those are Parts 2 and 3.
- No change to how feature flags are defined in code.
- No scheduled job. The state is computed when it is read.
- No deletion or export of workspace data at any point.

## Anti-goals

- Locking a workspace must never block a person from paying. Billing endpoints must always work.
- Locking must never block sign-in, the user's own profile, or the lockout status itself.
- A timing error must not lock a paying customer out. A paid workspace is never locked.

## Constraints

- Feature access is decided only in `plane/billing/services/entitlements.py`. The new rules must be added there or in a sibling module that entitlements uses, not duplicated in views.
- `AGENTS.md` requires every user-facing capability to have a `FeatureFlag` row. The access gate is access control, not a capability, so it gets no flag row. This is marked as a call to confirm below.
- Existing workspaces have no trial date. They need a one-time backfill.
- The existing free-plan fallback must keep working for workspaces that have paid before.

## Approaches

**A. Computed on read, one permission (chosen).** A workspace stores only its trial start date. Its access state (trial, paid, free, locked) is computed from that date and its subscriptions every time it is needed. One permission class checks the state on workspace endpoints. The web reads a status endpoint to show the lockout page.

- Trade-off: no scheduled job, and one function to test. The risk is an endpoint that does not use the shared permission, which a test sweep must catch.

**B. Stored state, updated by a daily job.** A job switches each workspace to "locked" on day 15.

- Rejected: a job that is late or fails leaves the wrong state in place, and it adds a moving part that is hard to see.

**C. Lockout in the web app only.** The browser shows the lockout page, but the API still works.

- Rejected: it is not a real lock. Paid features would still be reachable through the API.

## Design

### Data

- `Workspace.trial_started_at` (nullable datetime). New workspaces set it to their creation time. A migration sets it to the migration time for every existing workspace, so all current workspaces start a fresh 14 days on release.
- Trial length is a constant: `TRIAL_DAYS = 14`.

### Access state

A new function `workspace_access_state(workspace)` in `plane/billing/services/access.py` returns one of four values, checked in this order:

1. `trial` when `now < trial_started_at + 14 days`.
2. `paid` when the workspace's resolved plan is not the free plan. This uses the existing `resolve_workspace_plan`, which already reads active subscriptions.
3. `free` when the workspace has ever had a paid subscription, for example one that has ended. The resolved plan is then the free plan.
4. `locked` in every other case.

"Ever had a paid subscription" means any `Subscription` row for the workspace, or for its owner, whose plan is not the free plan. This is a call to confirm below.

### Entitlements during trial

While the state is `trial`, `has_feature(workspace, code)` is true for every active flag, and `feature_limit` returns "no limit" for number flags. Feature access does not depend on the plan during the trial. The existing checks for the flag's active status are kept.

### Enforcement

- A DRF permission class `WorkspaceAccessPermission` is added to the base workspace views, so every workspace endpoint uses it.
- When the state is `locked`, the permission returns `403` with the error code `workspace_locked`.
- Exempt endpoints: billing and payment endpoints, sign-in and session endpoints, the current user's profile, the instance settings the web needs to start, and the access-status endpoint itself.
- A new endpoint `GET /api/workspaces/<slug>/access-status/` returns `{state, trial_ends_at, is_admin}` for any workspace member.

### Web

- The web reads the access status when a workspace opens. For `locked`, it shows a lockout page.
- The lockout page shows the trial end date. For workspace admins, it links to the billing page. For other members, it shows a message only.
- If the API returns `workspace_locked`, the web shows the same page.

### Kill switch

A setting `WORKSPACE_ACCESS_GATE_ENABLED` (default on). When it is off, the permission allows everything and the status endpoint reports `paid`. This lets operations disable the gate without a deploy.

## Testing

- Unit tests for `workspace_access_state` covering every branch: a new trial, a trial that has just ended, a paid workspace, an expired paid workspace, and a workspace that has never paid.
- Tests that a paid workspace is never locked, including on the day the trial ends.
- Tests that during trial every active flag is granted and number flags have no limit.
- A sweep test that lists every workspace URL pattern and checks that each one uses `WorkspaceAccessPermission` or is on the exempt list. This is the main guard against gaps.
- API tests for `403 workspace_locked` on a normal endpoint, and for billing and profile endpoints still working while locked.
- Migration test: existing workspaces get a `trial_started_at` equal to the migration time.
- Web tests for the lockout page for admins and members.

## Calls made without you

- The kill switch is a setting, not a feature flag.
- The gate needs no `FeatureFlag` row, because it is access control and not a capability. The developer rule in `AGENTS.md` asks for confirmation on this, and it is listed below.
- The status endpoint is available to every member, so the web can show the right page.
- A paid subscription is recorded by the subscription row itself, and the owner's subscription counts for the workspace, as the existing plan resolution already does.

## Open items to confirm

1. Should the access gate get a `FeatureFlag` row, as `AGENTS.md` asks for new features? My recommendation is no, because it is not a capability.
2. Should "has paid before" include subscriptions bought by the owner outside this workspace? My recommendation is yes, because the existing plan resolution already counts them.

## Project split

1. Access gate (this document).
2. Plans and configurations in the admin panel, with the regrouped menus.
3. Per-workspace configuration, within the limits of its plan.
4. Bilingual admin panel (English and Persian), with a per-user language setting.

Parts 2 and 3 depend on part 1. Part 4 is independent and can run in parallel.
