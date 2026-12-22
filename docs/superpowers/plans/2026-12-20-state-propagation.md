# State Propagation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When all sub-work items of a work item are done, the parent becomes done; when all work items of a module are done, the module becomes done (and so on up the module tree). Other groups propagate on one child. Everything runs synchronously on save and is gated by the feature flag `auto_state_rollup`.

**Architecture:** Two pure rule functions (no DB) decide the target. A small DB layer walks up the parent chain (work items) and the module tree, stops as soon as a node does not change, and writes with `.update()` so the signal does not re-enter. A post_save receiver on `Issue` and `Module` covers normal writes; bulk and membership write sites call the same entry points explicitly.

**Tech Stack:** Django ORM, Python, pytest (`@pytest.mark.unit`, `@pytest.mark.contract`), billing feature flags (`has_feature`), existing `issue_activity` Celery task.

**Spec:** `docs/superpowers/specs/2026-12-20-state-propagation-design.md`

## Global Constraints

- Feature flag code is exactly `auto_state_rollup`, boolean, enabled for every plan.
- Done groups are exactly `completed` for now. `finished` is added to the set only when the finished-state-group work lands.
- Cancelled and triage work items are ignored by every rule.
- Work item manager `Issue.issue_objects` already excludes triage, archived, draft and soft-deleted items; use it for every read of children.
- No database schema change. The only migration is the billing flag registration.
- Commit message trailer: `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Cancelled child:** a parent whose only open child is cancelled becomes done when the other children are done. Test: `test_cancelled_child_does_not_block_parent_done`.
2. **Reopened child:** a child reopened after its parent was auto-completed moves the parent back to `started` or `unstarted`. Test: `test_reopened_child_reverts_auto_completed_parent`.
3. **Bulk auto-close:** old items closed by the nightly task update their parents and modules. Test: `test_auto_close_updates_parent_and_module`.
4. **Cyclic legacy data:** a parent cycle in old rows terminates. Test: `test_cyclic_parent_chain_terminates`.
5. **Membership removal:** removing the last open task from a module completes it; adding an open task back reverts it to `in-progress`. Test: `test_removing_last_open_task_completes_module`.

## Task 1: Feature flag and gate helper

**Files:**

- Create: `apps/api/plane/billing/migrations/0042_register_state_rollup_flag.py`
- Modify: `apps/api/plane/billing/services/entitlements.py`
- Test: `apps/api/plane/billing/tests/test_state_rollup_flag.py`

**Interfaces:**

- Produces: `STATE_ROLLUP_FLAG_CODE: str = "auto_state_rollup"`; `state_rollup_enabled(workspace) -> bool` (same shape as `estimate_rollup_enabled`, using `feature_gate_rejection`).

- [ ] **Step 1: Write the failing test**

```python
# Note: an inactive catalogue row (is_active=False) does not gate anything, so the
# gating cases must first set FeatureFlag.is_active=True.
def test_state_rollup_is_on_for_every_plan_by_default(workspace):
    FeatureFlag.objects.filter(code=STATE_ROLLUP_FLAG_CODE).update(is_active=True)
    assert state_rollup_enabled(workspace) is True

def test_state_rollup_is_off_when_flag_is_disabled_for_the_plan(workspace):
    FeatureFlag.objects.filter(code=STATE_ROLLUP_FLAG_CODE).update(is_active=True)
    PlanFeatureFlag.objects.filter(feature_flag__code=STATE_ROLLUP_FLAG_CODE).update(is_enabled=False)
    assert state_rollup_enabled(workspace) is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd apps/api && uv run pytest plane/billing/tests/test_state_rollup_flag.py -v`
Expected: FAIL with `ImportError` for `state_rollup_enabled`.

- [ ] **Step 3: Implement the migration and helper**

Migration follows `0041_register_role_access_matrix_flag.py` exactly, with `CODE = "auto_state_rollup"`, `limit_type="boolean"`, `is_public=True`, `is_active=False` (catalogue row is off until god-mode turns it on, as in 0041), and one `PlanFeatureFlag(is_enabled=True)` per plan. Dependency: `("billing", "0041_register_role_access_matrix_flag")`.

Helper: `return feature_gate_rejection(workspace, STATE_ROLLUP_FLAG_CODE) is None`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd apps/api && uv run pytest plane/billing/tests/test_state_rollup_flag.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/billing/migrations/0042_register_state_rollup_flag.py apps/api/plane/billing/services/entitlements.py apps/api/plane/billing/tests/test_state_rollup_flag.py
git commit -m "feat: register auto_state_rollup feature flag"
```

## Task 2: Pure rule functions

**Files:**

- Create: `apps/api/plane/utils/state_rollup.py`
- Test: `apps/api/plane/tests/unit/utils/test_state_rollup_rules.py`

**Interfaces:**

- Produces:
  - `DONE_GROUPS: frozenset[str] = frozenset({"completed"})`
  - `issue_target(child_groups: list[str], current_group: str) -> str | None`
  - `module_target(child_done: list[bool], current_status: str) -> str | None`

Rule for `issue_target`, in order:

1. Drop children in `cancelled` or `triage`. If none remain, return `None`.
2. If `current_group` is `cancelled` or `triage`, return `None`.
3. If every remaining child is in `DONE_GROUPS`: return `"completed"` when `current_group` is not done, else `None`.
4. Some child is open and the parent is done: return `"started"` if any open child is `started`, else `"unstarted"`.
5. Otherwise return the most advanced open group among children (order `backlog` < `unstarted` < `started`) when it is ahead of `current_group`, else `None`. Parents only move forward here.

Rule for `module_target`:

1. Empty list: `None`.
2. All `True`: `"completed"` when status is not `completed`, else `None`.
3. Some `False` and status is `completed`: `"in-progress"`.
4. Otherwise `None`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.unit
@pytest.mark.parametrize("children, current, expected", [
    (["completed", "completed"], "started", "completed"),
    (["completed", "started"], "unstarted", "started"),
    (["completed", "cancelled"], "started", "completed"),
    (["cancelled", "cancelled"], "started", None),
    (["completed", "completed"], "completed", None),
    (["completed", "backlog"], "completed", "unstarted"),
    (["unstarted"], "backlog", "unstarted"),
    (["backlog"], "started", None),
    (["triage"], "started", None),
    ([], "started", None),
    (["completed"], "cancelled", None),
])
def test_issue_target(children, current, expected):
    assert issue_target(children, current) == expected
```

Add `module_target` cases: `([True, True], "planned", "completed")`, `([True, False], "completed", "in-progress")`, `([True, False], "planned", None)`, `([], "completed", None)`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest plane/tests/unit/utils/test_state_rollup_rules.py -v`
Expected: FAIL with `ModuleNotFoundError: plane.utils.state_rollup`.

- [ ] **Step 3: Implement the two functions**

Plain functions, no imports from `plane.db`. Rank table `{"backlog": 0, "unstarted": 1, "started": 2}`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest plane/tests/unit/utils/test_state_rollup_rules.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/utils/state_rollup.py apps/api/plane/tests/unit/utils/test_state_rollup_rules.py
git commit -m "feat: pure rules for state rollup"
```

## Task 3: Work item propagation (DB layer)

**Files:**

- Modify: `apps/api/plane/utils/state_rollup.py`
- Test: `apps/api/plane/tests/contract/app/test_state_rollup_app.py`

**Interfaces:**

- Consumes: `issue_target`, `state_rollup_enabled`.
- Produces:
  - `propagate_from_issue(issue_id: UUID) -> None`: walks the ancestors of `issue_id` (the node itself is not recomputed), upward, stopping at the first node whose state does not change. For each changed node it calls `_recompute_modules_containing(node_id)`.
  - `_recompute_issue(issue) -> bool`: computes `issue_target` from its children's `state__group`, picks the target `State` (`State.objects.filter(project_id=..., group=target).order_by("-default", "sequence").first()`), and if none exists logs and returns `False`. Otherwise writes with `Issue.objects.filter(pk=...).update(state=..., completed_at=now or None)` and returns `True`.
  - No-op when `state_rollup_enabled(workspace)` is false.

- [ ] **Step 1: Write the failing contract tests**

Using the fixtures from `test_estimate_rollup_app.py`, create one parent in `started` with children in `started`, then:

```python
def test_all_children_done_completes_parent(project, states):
    parent = _issue(project, "P", state=states["started"])
    a = _issue(project, "A", state=states["started"], parent=parent)
    b = _issue(project, "B", state=states["started"], parent=parent)
    a.state = states["completed"]; a.save()
    assert _state_of(parent) == "started"          # one open child
    b.state = states["completed"]; b.save()
    assert _state_of(parent) == "completed"

def test_reopened_child_reverts_auto_completed_parent(project, states): ...
def test_cancelled_child_does_not_block_parent_done(project, states): ...
def test_cyclic_parent_chain_terminates(project, states): ...  # build a 2-cycle via .update(parent=...), call propagate_from_issue, assert returns
def test_nothing_changes_when_flag_is_off(project, states, workspace): ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest plane/tests/contract/app/test_state_rollup_app.py -v`
Expected: FAIL (propagation not wired yet).

- [ ] **Step 3: Implement the walk**

Loop with a `seen` set of issue ids. Stop when the current node is `None`, already seen, or its `_recompute_issue` returns `False`. Use `Issue.issue_objects` for reads so triage, archived and draft items are invisible to the rule.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/api && uv run pytest plane/tests/contract/app/test_state_rollup_app.py -v`
Expected: the Task 3 tests pass. Task 5 wires the save path, so the signal-driven cases pass only after Task 5.

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/utils/state_rollup.py apps/api/plane/tests/contract/app/test_state_rollup_app.py
git commit -m "feat: propagate work item state to ancestors"
```

## Task 4: Module propagation (DB layer)

**Files:**

- Modify: `apps/api/plane/utils/state_rollup.py`
- Test: `apps/api/plane/tests/contract/app/test_state_rollup_modules_app.py`

**Interfaces:**

- Consumes: `module_target`, `propagate_from_issue` (Task 3), `ModuleIssue`, `Module.parent`.
- Produces:
  - `_recompute_module(module) -> bool`: flags are `[issue in DONE_GROUPS for each non-cancelled ModuleIssue member]` plus `[child.status == "completed" for each non-cancelled child module]`. Target from `module_target`. Writes `Module.objects.filter(pk=...).update(status=target)`.
  - `_recompute_modules_containing(issue_id) -> None`: for each module the issue belongs to, `_recompute_module`; when it changed, `propagate_from_module(module.id)`.
  - `propagate_from_module(module_id: UUID) -> None`: walks parent modules upward, stopping at the first unchanged one.
  - Direct tasks of a parent module count too (decision D7 in this plan; confirm in review).

- [ ] **Step 1: Write the failing tests**

```python
def test_module_completes_when_all_its_tasks_complete(project, states, module): ...
def test_removing_last_open_task_completes_module(project, states, module): ...
def test_module_reverts_to_in_progress_when_open_task_added(project, states, module): ...
def test_parent_module_completes_when_child_modules_complete(project, states, epic, story): ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest plane/tests/contract/app/test_state_rollup_modules_app.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

Reuse the `seen` pattern from Task 3 for the module walk. Modules with `archived_at` set and modules with no members or children return `None` from `module_target`.

- [ ] **Step 4: Run tests to verify they pass**

Run the same command. Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/utils/state_rollup.py apps/api/plane/tests/contract/app/test_state_rollup_modules_app.py
git commit -m "feat: propagate module status through tasks and child modules"
```

## Task 5: Save hooks on Issue and Module

**Files:**

- Modify: `apps/api/plane/db/models/issue.py` (`TRACKED_FIELDS`, new receiver beside `clear_parent_own_estimates`, line ~837)
- Modify: `apps/api/plane/db/models/module.py` (new `post_save` receiver for `Module`)
- Test: `apps/api/plane/tests/contract/app/test_state_rollup_app.py` (add save-path cases)

**Interfaces:**

- Consumes: `propagate_from_issue`, `_recompute_modules_containing`, `propagate_from_module`, `state_rollup_enabled`.
- Produces: receivers `propagate_state_on_issue_save(sender, instance, created, **kwargs)` and `propagate_status_on_module_save(sender, instance, created, **kwargs)`.

Details:

- Add `"parent_id"` to `Issue.TRACKED_FIELDS` (currently only `"state_id"`), so the receiver can see a parent change through `has_changed`. Read the previous parent from the change tracker in `ChangeTrackerMixin` (`plane/db/mixins.py`) before writing; check the attribute name there first.
- Issue receiver: if created, or `state_id` changed, or `parent_id` changed, or `deleted_at` changed: `propagate_from_issue(instance.parent_id)`, `propagate_from_issue(old_parent_id)` when the parent changed, and `_recompute_modules_containing(instance.id)`.
- Module receiver: if `status` or `parent_id` changed: `propagate_from_module(instance.parent_id)` and the old parent when it changed.
- Both receivers return immediately when `state_rollup_enabled(workspace)` is false.

- [ ] **Step 1: Write the failing tests**

Add to the Task 3 and 4 files: `test_moving_child_to_another_parent_updates_both_parents`, `test_soft_deleting_last_open_child_completes_parent`, `test_module_parent_recomputed_when_child_module_status_changes`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest plane/tests/contract/app/test_state_rollup_app.py plane/tests/contract/app/test_state_rollup_modules_app.py -v`
Expected: the new cases FAIL.

- [ ] **Step 3: Implement the receivers and the TRACKED_FIELDS change**

Use `transaction.on_commit` only if the existing receivers do; otherwise run inline, the same as `clear_parent_own_estimates`.

- [ ] **Step 4: Run tests to verify they pass**

Same command. Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/db/models/issue.py apps/api/plane/db/models/module.py apps/api/plane/tests/contract/app/test_state_rollup_app.py apps/api/plane/tests/contract/app/test_state_rollup_modules_app.py
git commit -m "feat: run state rollup on issue and module saves"
```

## Task 6: Explicit wiring at bulk and membership write sites

`.update()`, `bulk_update` and `bulk_create` send no save signal, so each site below calls the entry points after its write. Verify each listed line before editing; a read-only line is not changed.

**Files:**

- Modify: `apps/api/plane/bgtasks/issue_automation_task.py` (`close_old_issues`, `bulk_update` of `state`, ~line 135): after the bulk update, `propagate_from_issue(parent_id)` for each closed issue and `_recompute_modules_containing(issue.id)`.
- Modify: `apps/api/plane/app/views/issue/sub_issue.py` (bulk re-parent, line 239): capture each sub-issue's previous `parent_id` before `bulk_update`; after it, propagate from both the old and new parents.
- Modify: `apps/api/plane/app/views/issue/archive.py` (bulk archive, line 341): after the update, propagate from each archived issue's parent.
- Modify: `apps/api/plane/app/views/module/issue.py` (create at 237 and 286; remove at 318–343; destroy at 349–370): after each write, `propagate_from_module` for the touched module ids through `_recompute_module` per module.
- Modify: `apps/api/plane/api/views/module.py` (bulk add at 725–757; delete rows at 572).
- Modify: `apps/api/plane/app/views/module/base.py` (delete rows at 760–779): recompute the deleted module's former parent.
- Modify: `apps/api/plane/app/views/issue/base.py` (lines 562, 823, 986): verify each; recompute where the write changes membership or state.
- Modify: `apps/api/plane/app/views/workspace/draft.py` (bulk create at 330).
- Not changed: `apps/api/plane/bgtasks/dummy_data_task.py`, `workspace_seed_task.py` (seed data, no user flow); `apps/api/plane/app/views/issue/sub_issue.py:123` only if it is a read.

Add one public entry point in `state_rollup.py` to keep call sites short:

- `propagate_for_changed_issues(issue_ids: Iterable[UUID]) -> None`: for each id, `propagate_from_issue(parent_id)` and `_recompute_modules_containing(id)`, with dedupe.
- `propagate_for_changed_modules(module_ids: Iterable[UUID]) -> None`.

- [ ] **Step 1: Write the failing contract tests**

```python
def test_auto_close_updates_parent_and_module(...): ...          # Review Focus 3
def test_bulk_reparent_updates_old_and_new_parent(...): ...
def test_bulk_add_to_module_reopens_completed_module(...): ...
def test_removing_last_open_task_completes_module(...): ...      # Review Focus 5
def test_module_delete_recomputes_former_parent(...): ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest plane/tests/contract/app/test_state_rollup_app.py plane/tests/contract/app/test_state_rollup_modules_app.py -v -k "auto_close or bulk or removing or module_delete"`
Expected: FAIL

- [ ] **Step 3: Add the calls at each listed site**

- [ ] **Step 4: Run tests to verify they pass**

Same command, then the full files. Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/utils/state_rollup.py apps/api/plane/bgtasks/issue_automation_task.py apps/api/plane/app/views/issue/sub_issue.py apps/api/plane/app/views/issue/archive.py apps/api/plane/app/views/module/issue.py apps/api/plane/app/views/module/base.py apps/api/plane/app/views/issue/base.py apps/api/plane/app/views/workspace/draft.py apps/api/plane/api/views/module.py apps/api/plane/tests/contract/app/test_state_rollup_app.py apps/api/plane/tests/contract/app/test_state_rollup_modules_app.py
git commit -m "feat: state rollup on bulk and membership write paths"
```

## Task 7: Block manual completion with open children

Decision D6 in the design: a manual change to a done group is rejected when open children exist.

**Files:**

- Modify: `apps/api/plane/app/serializers/issue.py` and `apps/api/plane/api/serializers/issue.py`: validation on `state` when the new group is in `DONE_GROUPS`, the state is changing, and `Issue.issue_objects.filter(parent_id=instance.pk).exclude(state__group__in=["cancelled", "triage"]).exclude(state__group__in=DONE_GROUPS).exists()`. Error: `{"state": "This item has open sub-items; it cannot be marked done."}`.
- Modify: the module status serializer: the same check against open tasks and open child modules.
- Skip the check when `state_rollup_enabled(workspace)` is false.

- [ ] **Step 1: Write the failing tests**

```python
def test_manual_done_rejected_while_child_open(...): ...
def test_manual_done_allowed_when_flag_off(...): ...
def test_manual_done_rejected_for_module_with_open_task(...): ...
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/api && uv run pytest plane/tests/contract/app/test_state_rollup_app.py -v -k manual`
Expected: FAIL

- [ ] **Step 3: Implement the validation in both serializers and the module serializer**

- [ ] **Step 4: Run tests to verify they pass**

Same command. Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/app/serializers/issue.py apps/api/plane/api/serializers/issue.py apps/api/plane/tests/contract/app/test_state_rollup_app.py
git commit -m "feat: reject manual done while sub-items are open"
```

## Task 8: Activity record for automatic changes

**Files:**

- Modify: `apps/api/plane/utils/state_rollup.py`: after each `_recompute_issue` write, `issue_activity.delay(type="issue.activity.updated", requested_data=json.dumps({"state": str(new_state.id), "automation": True}), actor_id=<current user or project.created_by_id>, issue_id=..., project_id=..., current_instance=json.dumps({"state": str(old_state_id)}), subscriber=False, epoch=int(timezone.now().timestamp()), notification=True)`. Same shape as `issue_automation_task.py`; the actor is taken from `get_current_user()` as in `estimate_rollup.py`.
- Modules: the issue activity pipeline has no module status record. Module changes are not recorded in this plan. Stated as a known gap in the final report.

- [ ] **Step 1: Write the failing test**

```python
def test_automatic_parent_change_writes_activity_with_automation_flag(...): ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd apps/api && uv run pytest plane/tests/contract/app/test_state_rollup_app.py -v -k automation_flag`
Expected: FAIL

- [ ] **Step 3: Implement the activity call**

- [ ] **Step 4: Run test to verify it passes**

Same command. Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/utils/state_rollup.py apps/api/plane/tests/contract/app/test_state_rollup_app.py
git commit -m "feat: record automatic state changes in history"
```

## Task 9: Full verification

- [ ] **Step 1: Run the unit and contract tests for this feature**

Run: `docker compose -f docker-compose-test.yml run --rm --build api-tests pytest -m unit plane/tests/unit/utils/test_state_rollup_rules.py plane/billing/tests/test_state_rollup_flag.py`
Run: `docker compose -f docker-compose-test.yml run --rm --build api-tests pytest plane/tests/contract/app/test_state_rollup_app.py plane/tests/contract/app/test_state_rollup_modules_app.py`
Expected: all PASS

- [ ] **Step 2: Run the existing rollup and hierarchy suites to catch regressions**

Run: `docker compose -f docker-compose-test.yml run --rm --build api-tests pytest plane/tests/contract/app/test_estimate_rollup_app.py plane/tests/contract/app/test_module_rollup_app.py plane/tests/contract/app/test_module_hierarchy_app.py plane/tests/contract/app/test_sub_issue_cross_project_scope_app.py`
Expected: PASS

- [ ] **Step 3: Lint**

Run: `cd apps/api && uv run ruff check . && uv run ruff format --check .`
Expected: no errors

- [ ] **Step 4: Report**

State the commands run and their output. The web UI is not changed: a parent that updates automatically shows the new state after the next refresh, not live.

## Notes for the executor

- Read `apps/api/plane/db/mixins.py` (`ChangeTrackerMixin`) before Task 5 to confirm how previous values are read.
- If the finished-state-group work has landed, add `"finished"` to `DONE_GROUPS` and re-run Task 2 and Task 9.
- Decisions this plan takes beyond the approved design, to be confirmed: direct tasks of a parent module count toward that module (Task 4); a user's own change to a parent is not recomputed, only its ancestors are (Task 3); the manual block in Task 7 also applies to modules.
