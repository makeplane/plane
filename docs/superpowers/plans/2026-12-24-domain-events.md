# Domain Events (Phase 1, plan 1 of 7) Implementation Plan

> **For agentic workers:** Task 1 was delegated to DeepSeek and is reviewed line by line. From Task 2 on, Claude writes the code itself (owner's order: sensitive work). Steps use checkbox syntax.

**Goal:** Every committed change to a tracked table writes one row to `domain_events`, with the right actor, whatever path made the change.

**Architecture:** A registry describes the tracked tables. SQL generated from it installs one `AFTER INSERT OR UPDATE OR DELETE` row trigger per table after every `migrate`. The application hands "who and why" to the database through `plane.*` session settings, only when it is about to write.

**Tech Stack:** Django 4.2, PostgreSQL 15, plpgsql, pytest.

**Spec:** `docs/superpowers/specs/2026-12-24-agentic-foundation-design.md` (section ۱)

## The seven plans of phase 1

1. Domain events (this file). 2. proto, hub, outbox reader, workflow trigger moved to it. 3. worker, server registration, server panel. 4. providers and models, existing AI endpoint, DeepSeek test. 5. quota, ledger, flags, usage views. 6. sales and congestion policies, token packs. 7. load test, demo deployment. Plans 3–6 ship the in-app guides for their screens (fa + en, instance admin / workspace admin / member).

## Global Constraints

- Nothing runs on the host. Tests: `docker compose -f docker-compose-test.yml run --rm --build api-tests pytest <paths>`.
- Tests run with `--nomigrations`; triggers must therefore come from `post_migrate`, not from a migration.
- Long texts are never copied into events; only their column name appears in `changed_fields`.
- A write that changes no tracked or masked column emits nothing.
- Existing history, notification and webhook paths are not touched.
- New files carry the AGPL header used in the repo.

## Review Focus

- `QuerySet.update` / `bulk_update` / `bulk_create` must emit events like `save()` does.
- A rolled-back transaction leaves no event; after a rolled-back savepoint the next write still has its actor.
- The actor of one request or task must not stick to the next one on a reused connection.
- Hard-deleting an already soft-deleted row emits nothing.
- With `DOMAIN_EVENTS_ENABLED=0` writes work and emit nothing.

---

### Task 1: model, registry and triggers

**Files:**
- Create: `apps/api/plane/db/models/domain_event.py`, `apps/api/plane/db/migrations/0164_domain_events.py`
- Create: `apps/api/plane/events/__init__.py`, `registry.py`, `sql.py`
- Create: `apps/api/plane/db/management/commands/domain_events.py`
- Modify: `apps/api/plane/db/models/__init__.py`, `apps/api/plane/db/apps.py`, `apps/api/plane/settings/common.py`
- Test: `apps/api/plane/tests/unit/db/test_domain_events.py`

**Interfaces (produces):**
- `DomainEvent` (table `domain_events`, not a `BaseModel`): `id` BigAutoField (orders events, serves as entity version), `event_id` UUID default `gen_random_uuid()` in the database, `type` char(64), `schema_version` smallint default 1, `occurred_at` default `now()` in the database, `workspace_id`, `project_id` (null), `entity_type` char(32), `entity_id`, `actor_type` char(16), `actor_id` (null), `origin` char(16), `previous` jsonb, `current` jsonb, `changed_fields` text[], `correlation_id` (null), `causation_event_id` (null), `chain_depth` smallint default 0, `published_at` (null). No foreign keys. Partial index on `id` where `published_at is null`; index on `occurred_at`. Every column the trigger omits needs a database default.
- `registry.TableSpec(table, entity, tracked: tuple, masked: tuple = (), project_column: str | None = "project_id", row_filter: str | None = None)`; `registry.TABLES: tuple[TableSpec, ...]`.
- `sql.install(connection) -> None` (idempotent), `sql.drop(connection) -> None`.
- `manage.py domain_events install|drop`; setting `DOMAIN_EVENTS_ENABLED` from env, default `"1"`; `post_migrate` installs when on and drops when off.

**Registry content** (table → entity: tracked | masked):
- issues → work_item: name state_id priority parent_id start_date target_date estimate_point_id type_id point archived_at completed_at is_draft | description_html agent_instructions_html technical_notes_html
- issue_assignees → work_item_assignee: issue_id assignee_id
- issue_labels → work_item_label: issue_id label_id
- issue_comments → comment: issue_id actor_id access parent_id | comment_html
- issue_relations → relation: issue_id related_issue_id relation_type
- issue_links → link: issue_id title | url
- file_assets → attachment (row_filter `entity_type = 'ISSUE_ATTACHMENT'`): issue_id is_uploaded is_archived
- cycles → cycle: name start_date end_date owned_by_id archived_at
- cycle_issues → cycle_item: cycle_id issue_id
- modules → module: name status start_date target_date lead_id parent_id archived_at
- module_issues → module_item: module_id issue_id
- projects → project (project_column `id`): name network project_lead_id default_assignee_id archived_at
- project_members → project_member: member_id role is_active
- workspace_members → workspace_member (project_column None): member_id role workspace_role_id is_active
- intake_issues → intake_item: issue_id status snoozed_till
- pages → page (project_column None): name access owned_by_id archived_at is_locked | description_html
- issue_worklogs → time_log: issue_id user_id start_time end_time duration_seconds is_running is_paused

**Trigger algorithm** (one function `plane_event_<table>` per spec; values built with `jsonb_build_object` of the listed columns only, never `to_jsonb(row)`):
- INSERT: `created`, `previous = {}`, `current` = tracked, `changed_fields` = tracked.
- UPDATE: `deleted_at` null→value: `deleted`; value→null: `restored`; still not null: nothing. Otherwise `changed_fields` = tracked and masked columns where `OLD.c IS DISTINCT FROM NEW.c`; empty: nothing; else `updated` with `previous`/`current` holding only the changed tracked columns.
- DELETE: nothing if `OLD.deleted_at` is set, else `deleted` with `previous` = tracked.
- `type` = `<entity>.<verb>`; context from `current_setting('plane.<name>', true)` for `actor_type` (default `SYSTEM`), `actor_id`, `origin` (default `system`), `correlation_id`, `causation_id`, `chain_depth` (default 0); empty string means null.
- After the insert: `PERFORM pg_notify('domain_events', '')` (Postgres merges duplicates inside one transaction).

- [ ] **Step 1: failing tests** in `test_domain_events.py`, reusing `plane/tests/unit/utils/workflow_factories.py`:
  `test_create_emits_one_event`, `test_update_records_old_and_new` (`previous == {"priority": "none"}`, `current == {"priority": "high"}`, `changed_fields == ["priority"]`), `test_noop_save_emits_nothing`, `test_description_change_is_flag_only` (name in `changed_fields`, text absent from `previous`/`current`), `test_queryset_update_emits`, `test_bulk_create_emits`, `test_soft_delete_and_restore`, `test_hard_delete_after_soft_delete_is_silent`, `test_rollback_leaves_no_event`, `test_every_table_spec_matches_the_schema` (each column exists in its table), `test_drop_stops_events`.
- [ ] **Step 2:** run the file; expect failure (`DomainEvent` missing).
- [ ] **Step 3:** implement. **Step 4:** run the file, expect pass; then `pytest plane/tests/unit` to show the triggers break nothing.
- [ ] **Step 5:** commit `feat(events): record changes to tracked tables in an outbox`.

### Task 2: actor context

**Files:**
- Create: `apps/api/plane/events/context.py`, `apps/api/plane/events/middleware.py`
- Modify: `apps/api/plane/settings/common.py` (middleware after `crum.CurrentRequestUserMiddleware`), `apps/api/plane/celery.py` (`task_prerun` / `task_postrun`), `apps/api/plane/utils/workflow_rules/engine.py`
- Test: `apps/api/plane/tests/unit/db/test_domain_event_context.py`

**Interfaces (produces):**
- `event_context(*, origin: str, actor_type: str | None = None, actor_id=None, correlation_id=None, causation_id=None, chain_depth: int = 0)`: context manager; nests; restores the outer context and the database settings on exit.
- Actor when `actor_type` is None: `crum.get_current_user()` read at write time → `("USER", id)`, else `("SYSTEM", None)`.
- `EventContextMiddleware`: `origin` = `api` for `/api/v1/`, `space` for `/api/public/`, else `ui`; new `correlation_id` per request.
- Celery: origin `task`. Workflow engine `run_rule`: origin `automation`, actor_type `AUTOMATION`.

**Approach:** `connections["default"].execute_wrapper` installed by `event_context`; before a statement starting with INSERT, UPDATE or DELETE run one `SELECT set_config(...)` for all six settings (session level). Remember "already applied" only outside an atomic block; inside one, apply before every write (a savepoint rollback reverts the settings). Reads cost nothing. On exit, if anything was applied, reset the six settings.

- [ ] **Step 1: failing tests:** `test_request_actor_and_origin` (session client PATCH on a work item → `("USER", user.id, "ui")`), `test_public_api_origin` (`origin == "api"`), `test_without_context_is_system`, `test_actor_survives_savepoint_rollback`, `test_context_does_not_leak_after_exit`, `test_workflow_action_is_automation`, `test_reads_run_no_extra_query`.
- [ ] **Step 2:** run, expect failure. **Step 3:** implement. **Step 4:** run this file, the Task 1 file and `plane/tests/unit/utils/test_workflow_engine.py`, expect pass.
- [ ] **Step 5:** commit `feat(events): say who and why on every event`.

### Task 3: retention and developer notes

**Files:**
- Modify: `apps/api/plane/bgtasks/cleanup_task.py`, `apps/api/plane/celery.py`
- Create: `docs/domain-events.md`
- Test: `apps/api/plane/tests/unit/bg_tasks/test_domain_event_cleanup.py`

**Interfaces (produces):** `delete_domain_events()` shared task; removes rows with `occurred_at` older than 30 days in batches of 1000 with a plain queryset delete (no archive copy); beat entry daily at 03:50 UTC.

- [ ] **Step 1: failing test** `test_old_events_are_removed` (31 days old removed, 29 days kept).
- [ ] **Step 2:** run, expect failure. **Step 3:** implement; `docs/domain-events.md` (Persian): event shape, how to track a new table, how to set context in a new writer, the on/off switch.
- [ ] **Step 4:** run, expect pass. **Step 5:** commit `feat(events): keep events for thirty days`.
