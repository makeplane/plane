# Role access control (configurable matrix)

**Status:** draft for approval. Nothing is built yet. Not committed.

**Why (PO):** the four roles (Admin, Manager, Member, Guest) should get the access they need for their work, and no more. The owner of the Projia instance must be able to set the outer limit, and each company (workspace) must be able to tighten it for its own people, without asking for a code change.

## Decisions (approved in conversation)

- **Hybrid control.** The instance owner (god-mode, `apps/admin`, route `/god-mode/`) sets an instance-wide ceiling per role. A workspace admin (`apps/web`, workspace settings) may only restrict below that ceiling. Nobody can grant more than the ceiling.
- **Feature flag `role_access_matrix`.** Registered in `apps/api/plane/billing` and active for every plan by default (AGENTS.md default). Gated with `has_feature(workspace, "role_access_matrix")`.

## Baseline matrix (from code, today)

Legend: Y = allowed, N = refused, Y\* = allowed with a gap below. Manager rows assume the `project_manager_role` flag is on (it is on for every plan).

| Capability                                       | Admin                  | Manager            | Member         | Guest                               | Where enforced                                       |
| ------------------------------------------------ | ---------------------- | ------------------ | -------------- | ----------------------------------- | ---------------------------------------------------- |
| View work items                                  | Y                      | Y                  | Y              | Y (restricted guest: own only)      | `ProjectEntityPermission`, `issue_hidden_from_guest` |
| Create / edit work item                          | Y                      | Y                  | Y              | N                                   | `ProjectEntityPermission`                            |
| Rename work item                                 | Y                      | Y                  | N              | N                                   | `issue_name_lock`                                    |
| Delete work item (own included)                  | Y                      | Y                  | N              | N                                   | `require_delete_rights`                              |
| Bulk delete work items                           | Y                      | Y                  | N              | N                                   | `BulkDeleteIssuesEndpoint`                           |
| Cancel work item / set estimate                  | Y                      | Y                  | N              | N                                   | `guard_work_item_changes`                            |
| Archive work items, modules, cycles              | Y                      | Y                  | Y              | N                                   | `BulkArchiveIssuesEndpoint`, archive endpoints       |
| Delete module / cycle                            | Y                      | Y                  | N              | N                                   | `require_delete_rights`                              |
| Accept / decline intake                          | Y                      | Y                  | N              | N                                   | intake `partial_update` (status only for managers)   |
| Delete own intake request                        | Y                      | Y                  | Y\*            | Y\*                                 | intake `destroy` (creator allowed)                   |
| Edit others' time logs                           | Y                      | Y                  | N              | N                                   | `is_project_manager`                                 |
| Comment, react, attach files                     | Y                      | Y                  | Y              | Y                                   | `allow_permission` incl. guest                       |
| Labels, states, estimate systems                 | Y                      | N                  | N              | N                                   | `allow_permission([ADMIN])`, `require_project_admin` |
| Project settings, members, archive, deploy board | Y                      | N                  | N              | N                                   | `ProjectAdminPermission`, `require_project_admin`    |
| Create project                                   | Y                      | Y                  | Y\*            | N                                   | `ProjectBasePermission` (POST)                       |
| Invite to workspace                              | Y                      | Y (role cap)       | Y\* (role cap) | N                                   | `WorkSpaceAdminPermission` + role cap                |
| Change workspace roles, remove members           | Y                      | N                  | N              | N                                   | `allow_permission([ADMIN])`                          |
| Workspace theme (write)                          | Y                      | N                  | Y\*            | N                                   | `WorkSpaceAdminPermission` (allows Member)           |
| Read teams                                       | Y                      | Y                  | Y              | N                                   | `READ_ROLES`                                         |
| Write teams and team roles                       | Y                      | N                  | N              | N                                   | `WRITE_ROLES`                                        |
| Hourly rates (read)                              | Y (all)                | project admin only | N              | N                                   | `visible_rate_member_ids`                            |
| Cost (auto-worked)                               | Y                      | N                  | N              | N                                   | `can_see_auto_cost`                                  |
| Company dashboard                                | Y (admin of workspace) | N                  | N              | N                                   | `company_dashboard_scope`                            |
| Pages (create, edit)                             | Y                      | Y                  | Y              | N (own only, unless guest view-all) | `ProjectPagePermission`                              |
| Pages (delete)                                   | Y                      | N                  | N              | N                                   | `ProjectPagePermission`                              |

### Gaps and excess found in the baseline

Excess (more access than the role should have, to confirm with owner):

1. **Member can write workspace themes.** `WorkspaceThemeViewSet` uses `WorkSpaceAdminPermission`, which allows `Member`. Likely unintended.
2. **Member or guest can delete own intake request.** `intake destroy` allows the creator. For statuses pending, rejected, snoozed, duplicate, it also deletes the work item. Declining is admin/manager only, so this is a way around that rule. Intended "withdraw my request" or a bug?
3. **Member can create projects.** `ProjectBasePermission` allows Member on POST, but its comment says only admins create projects. Intended (upstream Plane behaviour) or not?
4. **Member can invite workspace members** (capped at their own role). Intended (upstream behaviour) or not?
5. **Guests can read spend values, module report and estimate accuracy.** Need owner's view: spend is not the same as rates, so this may be intended.

Shortfall: none found in the manager table of `2026-12-12-project-manager-role-design.md`. Every row there is enforced in both the app API and the external API (`utils/permissions` includes MANAGER).

Coverage limit: this is a sample of the ~250 app endpoints and of the web gates, found by searching `allow_permission`, `permission_classes` and `require_*` calls. It is not a line-by-line audit. The implementation plan will include a full inventory test.

## Approaches considered

1. **Hard-coded role lists stay; god-mode only shows them (rejected).** Read-only, does not meet the request.
2. **Data-driven matrix for a fixed list of configurable capabilities (chosen).** A capability registry in code, a stored ceiling set in god-mode, optional workspace restriction. Non-configurable rules stay in code. Migration is gradual: capability by capability.
3. **Replace every hard-coded role check with the matrix (rejected for now).** Large refactor of ~250 endpoints and every web gate, high risk of regressions, no clear gain in v1.

## Design

### Capabilities (v1, configurable)

A code registry `plane/utils/access_policy.py` with a stable code, a label key and the default per role (= baseline above). v1 list (proposal, owner to confirm):

- `work_item.delete` (includes bulk delete)
- `work_item.cancel_estimate`
- `work_item.rename`
- `intake.decide`
- `time_log.edit_others`
- `project.create`
- `workspace.invite`
- `workspace.theme.manage`
- `intake.withdraw_own` (fixes gap 2 if the owner wants it off)
- `page.delete`

Everything else in the baseline stays fixed in code.

### Storage

- `InstanceAccessPolicy`: one row per (capability, role), `allowed` bool. Edited in god-mode only. Admin row is fixed to true and cannot be changed (no lockout of admins).
- `WorkspaceAccessPolicy`: one row per (workspace, capability, role), `allowed` bool. Only `False` restricts further. Written by workspace admins in `apps/web`. The API refuses a `True` above the instance ceiling.

Effective rule: `allowed = instance_allowed AND (workspace_row is None OR workspace_row.allowed)`.

### Feature flag

- Code `role_access_matrix`, registered in billing with `limit_type=boolean`, active, enabled for every plan.
- Flag **off** for a workspace's plan: the matrix is ignored, baseline behaviour applies, and the workspace editor is hidden. God-mode still stores its rows.
- Flag **on**: effective rule above applies.

### Enforcement

- New helper `has_capability(user, workspace, project_id, code)`, with a per-request cache.
- `allow_permission` gets an optional `capability=` argument. Endpoints that guard a configurable capability use it. Other endpoints are unchanged.
- Manager rows: the manager column follows the same rule. If the manager flag is off, manager is treated as member (as today).

### Web

- New endpoint `GET /api/workspaces/<slug>/access/effective/` returns the current user's allowed capabilities. The web hides controls using this data for configurable capabilities only. Other controls keep their current checks.
- Server still refuses; the web only hides what the server would refuse.

### Security rules (not configurable)

- Admin floor: admin always allowed for every capability.
- Guest privacy (own issues only when view-all is off), rate and cost visibility, authentication and tenancy checks stay in code.

## Tests

- Unit: effective-rule truth table (instance x workspace x flag on/off).
- Contract, per configurable capability and per role: allowed when rule is on, refused when off, both via app API and external API.
- Admin floor: cannot be turned off, even via direct API call.
- Workspace cannot grant above ceiling.
- Flag off: baseline behaviour, editors hidden.
- Web: hidden control when capability off (component test).

## i18n

All new user-facing text in all 24 locales. Both locale folders (`packages/i18n/src/locales` and `locales`) must be updated, per the project note on two locale folders.

## Changelist (to be filled at implementation)

Added: capability registry, two policy tables, flag registration, effective endpoint, god-mode page, workspace settings section, tests, locale strings.
Changed: `allow_permission` (new optional argument), guarded endpoints listed in the plan.
Removed: nothing.

## PO rationale (Persian)

- خواسته: مالک نمونه سقف دسترسی هر نقش را تعیین کند و هر شرکت بتواند برای افراد خودش سخت‌گیرتر کند، بدون اینکه کد تغییر کند.
- این که کسی بیش از سقف نمی‌تواند دسترسی بگیرد، و مدیر همیشه دسترسی کامل دارد، برای جلوگیری از قفل شدن کل نمونه است.

## Open questions (owner)

1. Confirm the v1 capability list above.
2. Gaps 1 to 5: which are intended, which should be removed?
3. Should the god-mode editor be instance-wide only, or also per plan later?
