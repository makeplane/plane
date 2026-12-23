# Workflow Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Instance admins define trigger / condition / action rules that run automatically on every customer's work items.

**Architecture:** A catalogue of blocks in code (`plane/utils/workflow_rules/`), rules and run history in three tables, one event hook in `issue_activity` and one hourly Celery Beat task. The renewal reminder stays the existing billing code and gains an on/off switch and channels.

**Tech Stack:** Django/DRF, Celery, React Router admin and web apps, `@plane/services`, `@plane/types`, `@plane/i18n`.

**Spec:** `docs/superpowers/specs/2026-12-23-workflow-engine-design.md`

## Global Constraints

- Every new user-facing text says "Projia"; web strings go to both `packages/i18n/src/locales` and `packages/i18n/locales`.
- Flag `workflow_engine`: granted to every plan, registered inactive; gate with `feature_gate_rejection` (inactive flag allows), never `plan.code`.
- SMS and Bale are off in the built-in rules, respect the user's channel switch and the `external_notification_channels` flag.
- A change the engine makes never starts another rule.
- Tests: `docker compose -f docker-compose-test.yml run --rm api-tests pytest <paths> -q -p no:cacheprovider`, one run at a time. Ports 3xxx only.

## Review Focus

- A duplicate relation stored as two rows (A→B and B→A) still counts as one partner.
- A soft-deleted relation is ignored.
- An assignee who is no longer an active project member, or is a bot, is not notified.
- A workspace locked by the access gate gets no rule runs.
- Editing the hours of a rule that is on does not reach back to work items already past the new mark.

## Rulings

- The subscription trigger exists only as the ready renewal rule (built on `billing/services/renewal.py`); the new-rule form does not offer it, so no second reminder can be built.
- The old three defaults move from `billing/workflow` to the bottom of the new admin page, so there is one "workflow" place.
- Turning the renewal rule off also stops the proforma invoice it issues.

---

### Task 1: Models and block catalogue

**Files:** create `apps/api/plane/db/models/workflow_rule.py`, `db/migrations/0162_workflow_engine.py`, `db/migrations/0163_seed_workflow_rules.py`, `utils/workflow_rules/__init__.py`, `utils/workflow_rules/catalog.py`; modify `db/models/__init__.py`, `db/models/notification.py`; test `tests/unit/utils/test_workflow_rule_catalog.py`.

**Interfaces — produces:**

- `WorkflowRule(name, code: str|None unique, is_enabled=False, enabled_at, trigger, trigger_config: dict, conditions: list, actions: list)`; `WorkflowRuleOptOut(rule, workspace)` unique; `WorkflowRun(rule, workspace, project, issue, dedupe_key, status in pending|success|failed|skipped, detail)` unique on `(rule, issue, dedupe_key)`.
- `catalog.validate_rule(data: dict) -> dict` (keys `name, trigger, trigger_config, conditions, actions`), raises `ValueError`.
- `catalog.BUILTIN_RULES: list[dict]` with codes `overdue_24_72`, `overdue_72`, `duplicate_done`.
- `NOTIFICATION_EVENT_WORKFLOW = "workflow_rule"`, in the log model's choices only (not in `NOTIFICATION_EVENTS`).

Block shapes: triggers `work_item.overdue {from_hours: 1..8760, to_hours: int>from_hours|null}`, `work_item.state_changed {state_group: backlog|unstarted|started|completed|cancelled}`; conditions `priority {priorities}`, `single_duplicate {}`; actions `notify {recipients: assignees|project_managers|workspace_admins, channels: in_app|sms|bale}`, `complete_duplicate {}` (only with `state_changed` + `completed`). Lists non-empty, at least one action, one of each type.

- [ ] Tests: every `BUILTIN_RULES` entry validates; `complete_duplicate` with an overdue trigger raises; `to_hours <= from_hours` raises; unknown trigger/condition/action, empty recipients, empty channels, no actions raise; extra config keys raise.
- [ ] Run RED, implement, run GREEN, commit.

### Task 2: Engine, state-change trigger, both actions

**Files:** create `utils/workflow_rules/engine.py`, `utils/workflow_rules/actions.py`, `bgtasks/workflow_rule_task.py`, `billing/migrations/0046_register_workflow_engine_flag.py`; modify `bgtasks/issue_activities_task.py`, `utils/notifications/messages.py`, `billing/services/entitlements.py` (`WORKFLOW_ENGINE_FLAG_CODE`), `billing/signals.py`, `settings/common.py` (Celery imports); test `tests/unit/utils/test_workflow_engine.py`.

**Interfaces — produces:**

- `engine.run_state_changed(issue_id, epoch: int) -> int` (runs started).
- `engine.run_rule(rule, issue, dedupe_key: str) -> WorkflowRun | None` (None: not applicable or already run).
- `actions.single_duplicate_partner(issue) -> Issue | None`; `actions.system_user() -> User` (bot `projia-system`, first/display name «سیستم»); `actions.Skip(Exception)`.
- `issue_activity(..., run_rules=True)`; the engine passes `run_rules=False`.
- In-app notification: `sender="in_app:workflow"`, `entity_name="issue"`, `data={"issue": {...}, "issue_activity": {"field": "workflow", "verb": "created", "new_value": text, ...}}`.

- [ ] Tests (flag missing → allowed): completing one of a one-to-one pair completes the other and records `success`; a third duplicate on either side does nothing; two rows A→B, B→A still completes; soft-deleted relation ignored; partner blocked → `skipped`; partner's project without a completed state → `failed`/`skipped` with a reason and no exception; rule off, workspace opted out, flag active and not granted, locked workspace → no run; same epoch twice → one run; `issue_activity` with a state change queues the rules task, with `run_rules=False` does not; `priority` condition excludes; notify creates one in-app row per recipient (no duplicates, no bots, no inactive members); SMS log only for users with the channel on and an address.
- [ ] Run RED, implement, run GREEN, commit.

### Task 3: Overdue trigger

**Files:** modify `utils/workflow_rules/engine.py`, `bgtasks/workflow_rule_task.py`, `celery.py`; test `tests/unit/utils/test_workflow_overdue.py`.

**Interfaces — produces:** `engine.deadline(issue) -> datetime` (start of the day after `target_date`, project timezone); `engine.run_overdue(now: datetime | None = None) -> int`; task `run_overdue_rules`, beat `crontab(minute=15)`.

A work item matches when `from_hours <= now - deadline < to_hours` and `deadline + from_hours >= rule.enabled_at`; `dedupe_key = target_date.isoformat()`.

- [ ] Tests: 23h nothing, 30h rule 1 only (assignee), 80h rule 2 only (assignee + project admin and manager); second run adds nothing; new due date notifies again; mark reached before `enabled_at` never; completed, cancelled, archived, draft excluded; Asia/Tehran project uses its own midnight; one failing item is recorded `failed` and the others still run.
- [ ] Run RED, implement, run GREEN, commit.

### Task 4: APIs and the renewal rule

**Files:** create `license/api/views/workflow_rule.py`, `app/views/workspace/workflow_rules.py`, `billing/migrations/0047_renewal_schedule_switch.py`; modify `license/urls.py`, `app/urls/workspace.py`, `billing/models.py`, `billing/api/serializers.py`, `billing/services/renewal.py`; test `tests/contract/app/test_workflow_rules_api.py`, `billing/tests/test_renewal_switch.py`.

**Interfaces — produces:**

- Instance admin: `GET|POST /api/instances/workflow-rules/`, `PATCH|DELETE /api/instances/workflow-rules/<pk>/`, `GET /api/instances/workflow-rules/runs/?rule=<pk>` (latest 100).
- Rule JSON: `{id, name, code, is_enabled, enabled_at, trigger, trigger_config, conditions, actions}`; run JSON: `{id, rule, rule_name, workspace_slug, issue_identifier, issue_name, status, detail, created_at}`.
- Workspace: `GET /api/workspaces/<slug>/workflow-rules/` (members; only rules that are on: `{id, name, is_on}`), `PATCH .../<pk>/ {is_on: bool}` (admins).
- Renewal schedule gains `is_enabled: bool = True`, `channels: list = ["in_app","sms","bale","email"]`.

- [ ] Tests: non-instance-admin 401/403; create invalid rule 400; built-in delete 400; turning on or changing `trigger_config` sets `enabled_at`, renaming does not; member cannot PATCH opt-out, admin can; renewal off sends nothing; channels `["in_app"]` sends only in-app; empty or unknown channel 400.
- [ ] Run RED, implement, run GREEN, commit.

### Task 5: Admin page

**Files:** create `packages/types/src/workflow-rules.ts`, `packages/services/src/workflow-rules/{index,workflow-rule.service}.ts`, `apps/admin/app/(all)/(dashboard)/workflow/{page,rule-form,run-history,renewal-rule-card,defaults-section}.tsx`, `workflow/form-model.ts`; modify admin `routes.ts`, sidebar menu, header, `i18n/admin-messages.ts`; delete `billing/workflow/page.tsx` and its tab; test `workflow/form-model.test.ts`.

**Interfaces — produces:** `WorkflowRuleService` (`list, create, update, remove, runs`); `form-model.ts`: `toPayload(draft)`, `toDraft(rule)`, `allowedActions(draft) -> TWorkflowActionType[]`.

- [ ] Tests: `allowedActions` offers `complete_duplicate` only for state_changed + completed; `toDraft` then `toPayload` round-trips each built-in; an emptied "to hours" becomes `null`.
- [ ] Run RED, implement, run GREEN, type check, commit.

### Task 6: Customer side

**Files:** create `apps/web/components/settings/workflow/workflow-rules-list.tsx` (+test), `apps/web/services/workflow-rules.service.ts`; modify the workspace workflow settings page, `notification-card/content.tsx` (`workflow` field), `workspace-settings.json` in every locale of both folders.

- [ ] Tests: the list shows each rule with a switch; a member sees it disabled; toggling calls `PATCH`; the `workflow` notification shows the server's sentence.
- [ ] Run RED, implement, run GREEN, type check, commit.

### Task 7: Verify and push

- [ ] Full API suite, web and admin tests, type checks, ruff; migrate the local database; see the admin page and the customer page in the browser; review the diff; push `feat/workflow-engine`. No merge into `preview`.
