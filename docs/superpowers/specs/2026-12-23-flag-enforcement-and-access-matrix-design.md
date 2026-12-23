# Feature flag enforcement and ten more access-matrix capabilities

**Date:** 2026-12-23
**Status:** approach approved in conversation ("start work 1 and 2")

## Intent

The PO wants every registered capability to be controllable per plan, and more role permissions to be configurable without code changes.

## Part 1: feature flags

### Findings (from code)

- 46 flags are registered. 35 have a server gate.
- Seven workspace features have a flag and no gate: `cycles`, `modules`, `views`, `estimates`, `intake`, `webhooks`, `analytics`.
- `analytic` (task report tab) and `home_tabs` are views over general work-item APIs. A server gate would break other pages, so they stay gated in the web app only.
- `design_system` and `design_system_template` cannot be gated per plan: `/design-system` has no workspace and no sign-in. They stay as they are.
- A plan created after the migrations gets only 17 flags.
- The admin flag list returns the first 50 rows.
- External SMS and Bale notifications have no flag.

### Design

- A view declares `feature_flag = <code>`. The base views refuse the call in `initial()`, after authentication and permissions, with 403 `{"error", "code": "feature_not_in_plan"}`.
- A missing or inactive flag row allows everything (existing convention).
- Write features refuse `POST`, `PUT`, `PATCH`. Reads and `DELETE` stay open, so existing data is readable and can be cleaned up. `analytics` refuses every method, because reading is the feature.
- Personal preferences (favorites, display properties) are never gated. `project-stats` is not gated: the project list uses it.
- Applies to the app API, the external API and the public intake form.
- Every plan-wide flag is granted to new plans. `projects` is not: it is a number limit, and a grant without a number refuses anyway.
- The admin flag list returns up to 1000 rows.
- New flag `external_notification_channels` (boolean, granted to every plan, inactive). Off: no SMS or Bale message is queued for that workspace.
- Web: a refused write shows the server's message; the Analytics entry is hidden when the plan lacks it.

### Known limits

- Work-item fields that point at a gated feature (for example `estimate_point` on a work item) are not blocked; the feature's own endpoints are.
- Webhooks already registered keep delivering when the flag goes off.

## Part 2: access matrix

Ten capabilities. The baseline is today's behaviour, so nothing changes until an admin edits the matrix.

| Capability               | Admin | Manager | Member | Guest | Level     |
| ------------------------ | ----- | ------- | ------ | ----- | --------- |
| `cycle.delete`           | Y     | Y       | N      | N     | project   |
| `module.delete`          | Y     | Y       | N      | N     | project   |
| `work_item.archive`      | Y     | Y       | Y      | N     | project   |
| `page.create`            | Y     | Y       | Y      | N     | project   |
| `label.manage`           | Y     | N       | N      | N     | project   |
| `state.manage`           | Y     | N       | N      | N     | project   |
| `estimate.manage`        | Y     | N       | N      | N     | project   |
| `project.members.manage` | Y     | N       | N      | N     | project   |
| `team.manage`            | Y     | N       | N      | N     | workspace |
| `data.export`            | Y     | Y       | Y      | N     | workspace |

- `work_item.delete` covered cycle and module delete until now. A data migration copies its stored rows to the two new codes, so a narrowed instance stays narrowed.
- `project.members.manage` lets a non-admin add members below their own role and remove members below their own role. Changing an existing member's role stays admin only. This stops a granted role from promoting itself.
- The external API keeps its current rules while the matrix is off for the workspace. When it is on, it follows the matrix, the same as the app API.
- Creator rules stay: whoever created a cycle or module keeps today's delete behaviour.
- Rate and cost visibility and guest privacy stay fixed in code.

## Approaches considered

1. **Per-view declaration checked in the base views (chosen).** One place enforces; each view states its flag. Easy to test and to read.
2. Checks written inside every method, as older gates do. About 40 copies, easy to miss one.
3. URL-prefix middleware. No per-view edits, but it breaks silently when a route changes.

## Testing

Each gate and each capability has an off case and an allowed case. Escalation cases for member management. Baseline unchanged is asserted for every new capability.
