# Workflow settings with instance defaults and workspace overrides

Status: approved. The decisions are recorded under Decisions below.
Date: 2026-12-21

## Intent

Today the automatic workflow rules are either fixed or configured in a single project's settings:

- The state rollup (`auto_state_rollup`) has no parameters. It is only on or off, through the feature flag.
- Blocking (`blocked_by`) is a fixed correctness rule with no setting.
- Auto close is set per project (`Project.close_in`, 0 to 12 months) on the project automations page.

Instance admins and workspace admins have no single place to see which automations run and to change them. This design adds one. The instance sets defaults in the admin panel, and each workspace can override them within the limits the instance allows. The workspace admin sees and edits the same settings in the customer app.

## Goals

1. An instance admin sets a default for each configurable automation in the admin panel.
2. A workspace admin sees the effective value of every automation in the customer app and can override the configurable ones.
3. Every automation that exists today is listed, with its current effective value and whether it can be changed.
4. Each automation stays gated by its plan feature flag, as the AGENTS.md rules require.

## Non-goals

- Making blocking configurable. It is listed as read-only. Turning it off would let blocked items move, which is the bug fixed in `462be4224`.
- A rule builder or custom automations. Only the automations listed in the catalog below exist.
- Per-project overrides of the rollup. The rollup is per workspace.

## Anti-goals

- A workspace must not be able to set a value outside the range the instance allows. A value out of range is refused, not clamped.
- Turning a setting off must not silently change data that already exists. Items that were already completed or closed stay as they are.
- The settings page must not be a second source of truth for the flags. The flags keep their meaning, and the page reads them.

## Constraints

- Every new capability gets a `FeatureFlag` row, and it is granted to every plan by default unless told otherwise (AGENTS.md). This is an open question (Q2).
- Reads of a feature go through `has_feature` and `feature_limit` in `plane.billing.services.entitlements`. Plans are not compared by code.
- Admin panel changes are written to the admin access log (`AdminAccessLogEndpoint`, billing app).
- Ports stay in the 3xxx range.
- A changelist and a short Persian PO rationale go into the PR, as AGENTS.md requires.

## Approaches considered

1. **Plan-only switches.** The instance turns each automation on or off per plan or workspace. The workspace only sees its state and edits `close_in` on each project. No new data model. Rejected: the workspace cannot change anything except auto close, so the customer app would not match the goal.
2. **Override model (chosen).** One instance default per automation, and a workspace value that overrides it within the allowed range. Both panels use the same catalog and the same resolver. Needs a new table and new endpoints.
3. **Two separate pages.** The instance controls plans only. Each workspace keeps its own settings with no inheritance. Simpler, but two sources of truth, and a workspace cannot tell what the instance expects.

## Design

### Automation catalog

A code-defined list in `plane/utils/workflow_settings.py`. Each entry has:

| key            | what it does                                      | flag                 | configurable  | parameters         |
| -------------- | ------------------------------------------------- | -------------------- | ------------- | ------------------ |
| `state_rollup` | Moves a parent to the state its children call for | `auto_state_rollup`  | yes           | `enabled` (bool)   |
| `blocked_gate` | Refuses start or complete while a blocker is open | none (always on)     | no, read-only | none               |
| `auto_close`   | Closes items not updated for N months             | none today (ungated) | yes           | `months` (0 to 12) |

Auto close runs without a plan flag today, and it stays that way (Q2).

`archive_in` on `Project` is also an automatic process. It is listed as an open question (Q3).

### Storage

A new table `WorkflowSetting`:

- `workspace` (nullable FK). `NULL` means the instance default.
- `key` (text, one of the catalog keys).
- `value` (JSON).
- Unique on `(workspace, key)`.

My call: this is a new table, not `WorkspaceFeatureFlag.config`. That JSON field belongs to a feature grant, and the overrides here need instance-level defaults that the grant has no place for.

The override in a workspace is a row with `workspace` set. Without a row, the workspace inherits the instance default. Without a default row, the catalog value is used.

### Resolution

One function, `effective_setting(workspace, key)`, returns the value in this order: workspace row, instance row, catalog default. The rollup, the auto-close task and the API read through it. Nothing else reads the table directly.

Two checks run before a value is used:

1. The plan flag is granted for the workspace (`has_feature`). If not, the automation is off and the page says so.
2. The value is inside the range the instance set (`months` between 0 and 12, for example).

### Auto close and the project setting

`Project.close_in` stays. Rule: **a project with its own `close_in` above 0 keeps it. A project at 0 uses the workspace value.** This keeps existing projects unchanged. (Open question Q1 asks whether the workspace value should always win.)

### Admin panel (apps/admin)

A new page under Billing, "Workflow", lists the catalog. It has a default value per automation, and for each workspace a row with its override. It reuses the existing workspaces page for the search. Every change writes to the admin access log.

### Customer app (apps/web)

A new workspace settings page, "Workflow", lists the catalog with the effective value and where it comes from ("instance default" or "workspace"). Configurable automations can be edited inside the allowed range. Blocking shows as read-only with a short explanation. The existing project automations page stays, and it shows the workspace value when the project is at 0.

### API

- `GET /workflow-settings/` returns the catalog with effective values for the workspace.
- `PATCH /workflow-settings/` updates the workspace override (workspace admin).
- Admin endpoints for instance defaults live under the billing admin API, next to the feature flag endpoints.

### Feature flag

`workflow_settings` controls the page itself. It is granted to every plan by default unless the developer decides otherwise (Q2).

## Testing

- Unit: resolution order (workspace, instance, catalog), range checks, and the project 0 rule.
- Contract: the endpoints, with the flag on and with the flag off (the off case must be refused).
- Contract: a workspace value does not change items that are already completed.
- Web: the page lists every catalog entry, shows blocking as read-only, and shows the source of each value.

## PO rationale (Persian)

ادمین سراسری باید بتواند از یک جا ببیند کدام اتوماسیون‌ها روی کار هستند و مقدار پیش‌فرض را تعیین کند. ادمین هر workspace باید بتواند در محدودهٔ مجاز همان را برای تیم خودش تنظیم کند، بدون اینکه به توسعه‌دهنده نیاز داشته باشد. قانون مسدودیت ثابت می‌ماند، چون خاموش شدن آن آیتم‌های مسدود را جابه‌جا می‌کند.

## Decisions

- **Q1 (approved).** A project's own `close_in` above 0 wins. The workspace value applies only to projects set to 0.
- **Q2 (approved).** The settings page is behind a new flag, `workflow_settings`, granted to every plan by default. Auto close stays ungated: no new flag for it, so existing workspaces keep their behavior.
- **Q3 (my call, approved with the rest).** Auto-archive (`Project.archive_in`) is out of this change and stays where it is. It can join the page in a later change, when its own rules are decided.
