# Workflow settings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let an instance admin set default values for the workflow automations in the admin panel, and let each workspace override them within the allowed range from the customer app.

**Architecture:** A code catalog lists the automations. A `WorkflowSetting` table holds instance defaults (`workspace` NULL) and workspace overrides. One resolver, `effective_setting`, returns the value in the order workspace, instance, catalog default. The state rollup and the auto-close task read through it. Two API surfaces expose it: the billing admin API for instance defaults and a workspace API for overrides. The admin panel and the customer app each get a Workflow page on top of those.

**Tech Stack:** Django/DRF (apps/api, pytest contract tests), React Router + Vite (apps/web and apps/admin, vitest), Django migrations in `plane/db` and `plane/billing`.

**Spec:** `docs/superpowers/specs/2026-12-21-workflow-settings-design.md`

## Global Constraints

- Configurable values: `state_rollup.enabled` (bool), `auto_close.months` (int, 0 to 12). Values outside the range are refused with HTTP 400, never clamped.
- Blocking (`blocked_gate`) is read-only. Its value can never be written through any endpoint.
- Feature flag code for the page: `workflow_settings`. Registered in a migration, granted to every plan, catalogue row `is_active=False`, matching migration `0043_register_work_items_report_flag.py`.
- `auto_close` has no plan flag. Do not add one.
- No code branches on `plan.code`. Use `has_feature` and `feature_limit` from `plane.billing.services.entitlements`.
- New user-facing text is in Persian in the fa locale and English in the en locale, and says "Projia" where a product name is needed.
- Local ports stay in the 3xxx range.
- Every feature test has an on case and an off case.

## Review Focus

1. A workspace sends `auto_close.months` = 13 or -1 or "abc": refused with 400, stored value unchanged.
2. A project with its own `close_in` = 3 keeps 3 when the workspace sets 6; a project at 0 takes 6.
3. The instance default changes after a workspace already overrode the key: the workspace keeps its override.
4. The `workflow_settings` flag is off for a workspace: GET and PATCH are refused, and the automations keep running with their stored values.
5. A key not in the catalog is refused on both endpoints (400), and no row is written.

Each line has its test in the owning task below.

---

### Task 1: Catalog, validation and the resolver

**Files:**

- Create: `apps/api/plane/utils/workflow_settings.py`
- Create: `apps/api/plane/db/models/workflow_setting.py`
- Modify: `apps/api/plane/db/models/__init__.py` (export `WorkflowSetting`)
- Create: `apps/api/plane/db/migrations/0158_workflow_setting.py`
- Test: `apps/api/plane/tests/unit/utils/test_workflow_settings.py`

**Interfaces:**

- Produces:
  - `AUTOMATIONS: dict[str, AutomationSpec]` with keys `state_rollup`, `auto_close`, `blocked_gate`. `AutomationSpec` holds `key`, `default` (any), `configurable` (bool), `flag_code` (str or None).
  - `validate_value(key: str, value: Any) -> Any`: raises `ValueError` for an unknown key, a non-configurable key, or an out-of-range value.
  - `effective_setting(workspace: Workspace | None, key: str) -> Any`
  - `set_instance_default(key: str, value: Any, actor: User) -> WorkflowSetting`
  - `set_workspace_override(workspace: Workspace, key: str, value: Any, actor: User) -> WorkflowSetting`
  - `WorkflowSetting` model: `workspace` (nullable FK to Workspace, related name `workflow_settings`), `key` (CharField 64), `value` (JSONField), `updated_by` (FK to User, nullable). `unique_together = (workspace, key)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_workspace_override_beats_instance_default(workspace, create_user):
    set_instance_default("auto_close", 3, create_user)
    set_workspace_override(workspace, "auto_close", 6, create_user)
    assert effective_setting(workspace, "auto_close") == 6

def test_instance_default_applies_without_override(workspace, create_user):
    set_instance_default("auto_close", 3, create_user)
    assert effective_setting(workspace, "auto_close") == 3

def test_catalog_default_applies_without_any_row(workspace):
    assert effective_setting(workspace, "auto_close") == 0

def test_months_out_of_range_is_refused(workspace, create_user):
    for bad in (13, -1, "abc"):
        with pytest.raises(ValueError):
            set_workspace_override(workspace, "auto_close", bad, create_user)

def test_blocked_gate_cannot_be_written(workspace, create_user):
    with pytest.raises(ValueError):
        set_workspace_override(workspace, "blocked_gate", False, create_user)

def test_unknown_key_is_refused(workspace, create_user):
    with pytest.raises(ValueError):
        set_workspace_override(workspace, "not_a_key", 1, create_user)
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `kiri compose -f docker-compose-local.yml exec -T api python -m pytest plane/tests/unit/utils/test_workflow_settings.py -q`
Expected: FAIL with `ModuleNotFoundError: plane.utils.workflow_settings`

- [ ] **Step 3: Implement the model, the migration and the resolver**

The resolver is three lookups in order: the workspace row, the row with `workspace` NULL, then `AUTOMATIONS[key].default`. `set_*` calls `validate_value` first, then `update_or_create`. Create the migration with `makemigrations db`; do not write it by hand.

- [ ] **Step 4: Run the tests and confirm they pass**

Run: same command as Step 2. Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/utils/workflow_settings.py apps/api/plane/db/models/workflow_setting.py apps/api/plane/db/models/__init__.py apps/api/plane/db/migrations/0158_workflow_setting.py apps/api/plane/tests/unit/utils/test_workflow_settings.py
git commit -m "feat(workflow): add the automation catalog and the setting resolver"
```

---

### Task 2: Register the `workflow_settings` flag

**Files:**

- Create: `apps/api/plane/billing/migrations/0044_register_workflow_settings_flag.py`
- Modify: `apps/api/plane/billing/signals.py` (add `"workflow_settings"` to `DEFAULT_ON_FOR_NEW_PLANS`)
- Test: `apps/api/plane/billing/tests/test_default_flag_grants_on_new_plan.py` (add one test)

**Interfaces:**

- Consumes: `FeatureFlag`, `Plan`, `PlanFeatureFlag` from the billing app.
- Produces: flag code `workflow_settings`, used by Task 5 and Task 6 through `has_feature(workspace, "workflow_settings")`.

- [ ] **Step 1: Write the failing test**

```python
@pytest.mark.django_db
def test_new_plan_gets_workflow_settings_flag_enabled():
    FeatureFlag.objects.create(code="workflow_settings", name="Workflow settings", limit_type="boolean")
    plan = Plan.objects.create(code="team", name="Team")
    grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag__code="workflow_settings")
    assert grant.is_enabled is True
    assert "workflow_settings" in DEFAULT_ON_FOR_NEW_PLANS
```

- [ ] **Step 2: Run and confirm it fails.** Expected: FAIL, `DoesNotExist`.

- [ ] **Step 3: Write the migration** following `0043_register_work_items_report_flag.py` exactly: `get_or_create` the flag with `is_active=False` and `is_public=False`, then grant it to every existing plan with `is_enabled=True`. Add the code to `DEFAULT_ON_FOR_NEW_PLANS`.

- [ ] **Step 4: Run and confirm it passes**, plus `makemigrations --check` reports no changes.

- [ ] **Step 5: Commit** with `feat(billing): register the workflow_settings feature flag`.

---

### Task 3: The state rollup reads its setting

**Files:**

- Modify: `apps/api/plane/billing/services/entitlements.py` (`state_rollup_enabled`)
- Test: `apps/api/plane/tests/contract/app/test_state_rollup_app.py` (add cases)

**Interfaces:**

- Consumes: `effective_setting(workspace, "state_rollup")` from Task 1. The key's value is a dict `{"enabled": bool}`, so the default in the catalog is `{"enabled": True}`.
- Produces: `state_rollup_enabled(workspace)` returns True only when the flag is granted and the effective `enabled` is True.

- [ ] **Step 1: Write the failing tests**

```python
def test_rollup_stays_off_when_the_workspace_disables_it(project, states, workspace, create_user):
    set_workspace_override(workspace, "state_rollup", {"enabled": False}, create_user)
    # build a parent whose only child completes, as in test_all_children_done_completes_parent
    ...
    assert _state_of(parent) == "started"

def test_rollup_runs_when_the_setting_is_on_and_the_flag_is_granted(...):
    ...
    assert _state_of(parent) == "completed"
```

- [ ] **Step 2: Run and confirm the first test fails** (the override is ignored today).

- [ ] **Step 3: Change `state_rollup_enabled`** to return `feature_gate_rejection(...) is None and effective_setting(workspace, "state_rollup")["enabled"]`.

- [ ] **Step 4: Run the whole `test_state_rollup_app.py` and `test_blocked_automatic_moves_app.py`.** Expected: all pass.

- [ ] **Step 5: Commit** with `feat(workflow): the state rollup follows its workflow setting`.

---

### Task 4: Auto close uses the project value, then the workspace value

**Files:**

- Modify: `apps/api/plane/bgtasks/issue_automation_task.py` (`close_old_issues`)
- Test: `apps/api/plane/tests/contract/app/test_blocked_automatic_moves_app.py` (add cases, or a new file `test_workflow_auto_close_app.py`)

**Interfaces:**

- Consumes: `effective_setting(workspace, "auto_close")` (an int).
- Produces: for each project, `months = project.close_in if project.close_in > 0 else effective_setting(project.workspace, "auto_close")`. A project whose `months` is 0 is skipped.

Note: today the query starts from `Project.objects.filter(close_in__gt=0)`. It must iterate all unarchived projects, because a project at 0 can now get a workspace value.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_project_with_its_own_period_keeps_it(...):
    # project.close_in = 3, workspace override = 6, item untouched for 4 months
    close_old_issues()
    assert _state_of(item) == "started"   # 4 months is past 3, so it closes at 3

def test_a_project_at_zero_takes_the_workspace_period(...):
    # project.close_in = 0, workspace override = 6, item untouched for 7 months
    close_old_issues()
    assert _state_of(item) == "completed"

def test_a_project_at_zero_stays_open_when_the_workspace_period_is_zero(...):
    # project.close_in = 0, no override, item untouched for 24 months
    close_old_issues()
    assert _state_of(item) == "started"
```

- [ ] **Step 2: Run and confirm the second test fails** (the project is skipped today).

- [ ] **Step 3: Change `close_old_issues`** to compute `months` per project as above and use it in `timezone.now() - timedelta(days=months * 30)`. Keep the `bulk_update` and activity logic unchanged.

- [ ] **Step 4: Run the three new tests and the existing auto-close tests.** Expected: all pass.

- [ ] **Step 5: Commit** with `feat(workflow): auto close falls back to the workspace period`.

---

### Task 5: Workspace API for overrides

**Files:**

- Create: `apps/api/plane/app/views/workspace/workflow_settings.py`
- Modify: `apps/api/plane/app/urls/workspace.py` (add `workspaces/<slug:slug>/workflow-settings/`)
- Test: `apps/api/plane/tests/contract/app/test_workflow_settings_workspace_app.py`

**Interfaces:**

- Consumes: `WorkSpaceAdminPermission` (`plane/app/permissions/workspace.py`), `has_feature(workspace, "workflow_settings")`, `effective_setting`, `set_workspace_override`, `AUTOMATIONS`.
- Produces:
  - `GET .../workflow-settings/` returns `[{"key", "configurable", "value", "source"}]` where `source` is `"workspace"`, `"instance"` or `"default"`. A flag-off workspace gets 403 with the Persian message `"تنظیمات workflow در پلن این ورک‌اسپیس فعال نیست."`.
  - `PATCH .../workflow-settings/` with body `{"key": str, "value": any}` returns the same item. It returns 400 for an unknown key, a non-configurable key, or an out-of-range value.

- [ ] **Step 1: Write the failing tests**, one per Review Focus line that touches this surface (1, 4, 5), plus:

```python
def test_patch_with_months_13_is_refused_and_nothing_is_written(...):
    resp = client.patch(url, {"key": "auto_close", "value": 13}, format="json")
    assert resp.status_code == 400
    assert not WorkflowSetting.objects.filter(workspace=workspace, key="auto_close").exists()

def test_flag_off_refuses_get_and_patch(...):
    # the workflow_settings flag is not granted to the workspace's plan
    assert client.get(url).status_code == 403
    assert client.patch(url, {...}, format="json").status_code == 403
```

- [ ] **Step 2: Run and confirm failures** (404 for the missing route).

- [ ] **Step 3: Implement the view** as a `BaseAPIView` with `permission_classes = [WorkSpaceAdminPermission]`, the feature check first, then the service call. Map `ValueError` to 400 with the message.

- [ ] **Step 4: Run the test file.** Expected: all pass.

- [ ] **Step 5: Commit** with `feat(workflow): workspace API for workflow overrides`.

---

### Task 6: Instance defaults in the billing admin API

**Files:**

- Modify: `apps/api/plane/billing/api/views/admin_views.py` (add `WorkflowSettingDefaultsEndpoint`)
- Modify: `apps/api/plane/billing/api/urls.py` (add `admin/workflow-settings/`)
- Test: `apps/api/plane/billing/tests/test_workflow_settings_admin.py`

**Interfaces:**

- Consumes: `BillingAdminAPIView` (the base the feature-flag endpoints use), `set_instance_default`, `AUTOMATIONS`, the admin access-log helper used by the other endpoints in `admin_views.py`.
- Produces: `GET admin/workflow-settings/` returns the catalog with the instance default for each key. `PATCH` with `{"key", "value"}` sets it, writes an access-log entry, and returns the item. Validation and the read-only rule match Task 1.

- [ ] **Step 1: Write the failing tests**: GET returns each catalog key; PATCH sets `auto_close` to 3 and a follow-up `effective_setting` in a fresh workspace returns 3; PATCH `blocked_gate` returns 400; PATCH with a non-admin user returns 403; the access log gets one entry.

- [ ] **Step 2: Run and confirm failures.**

- [ ] **Step 3: Implement the endpoint** next to the `FeatureFlagListCreateEndpoint` and register the URL beside `billing-feature-flags`.

- [ ] **Step 4: Run the test file.** Expected: all pass.

- [ ] **Step 5: Commit** with `feat(workflow): instance defaults in the billing admin API`.

---

### Task 7: Customer app Workflow page

**Files:**

- Create: `apps/web/app/(all)/[workspaceSlug]/(settings)/settings/(workspace)/workflow/page.tsx`
- Create: `apps/web/components/settings/workflow/workflow-settings-list.tsx`
- Create: `apps/web/components/settings/workflow/workflow-settings.service.ts`
- Modify: `packages/constants/src/settings/workspace.ts` (add a nav entry for `workflow`)
- Modify: `packages/i18n/src/locales/en/settings.json` and `packages/i18n/src/locales/fa/settings.json` (add keys under `workflow_settings`)
- Test: `apps/web/components/settings/workflow/workflow-settings-list.test.tsx`

**Interfaces:**

- Consumes: `GET` and `PATCH .../workflow-settings/` from Task 5, with the item shape `{key, configurable, value, source}`.
- Produces: the page lists every item. Configurable items have an input inside the range. A `configurable: false` item (`blocked_gate`) shows as read-only with its explanation. The source is shown as text beside each value. A 403 hides the page with an explanation.

- [ ] **Step 1: Write the failing vitest cases**: lists all three keys; `blocked_gate` has no input; `auto_close` rejects 13 in the input and does not call PATCH; `source` text renders for each item.

- [ ] **Step 2: Run `npx vitest run components/settings/workflow` and confirm failures.**

- [ ] **Step 3: Implement the service, the list and the page.** Use primitives from `@makeplane/propel`, and `@plane/blocks` for composite pieces, per AGENTS.md.

- [ ] **Step 4: Run the tests and `npx oxfmt --check` on the new files.** Expected: pass.

- [ ] **Step 5: Commit** with `feat(workflow): workspace Workflow page in the customer app`.

---

### Task 8: Admin panel Workflow page

**Files:**

- Create: `apps/admin/app/(all)/(dashboard)/billing/workflow/page.tsx`
- Create: `apps/admin/components/workflow/workflow-defaults-list.tsx`
- Modify: the admin billing navigation (the same place "Feature flags" is listed)
- Test: `apps/admin/components/workflow/workflow-defaults-list.test.tsx`

**Interfaces:**

- Consumes: `GET` and `PATCH admin/workflow-settings/` from Task 6.
- Produces: the instance defaults table with one editable value per configurable key, and a link from each workspace row in `billing/workspaces/[slug]` to its override. The override is set through Task 5's endpoint, called from the admin page with the workspace slug.

- [ ] **Step 1: Write the failing vitest cases**: lists the catalog; saves a valid default; shows the 400 message for 13 months.

- [ ] **Step 2: Run and confirm failures.**

- [ ] **Step 3: Implement the page and the list**, reusing the feature-flags page layout.

- [ ] **Step 4: Run the tests and the format check.** Expected: pass.

- [ ] **Step 5: Commit** with `feat(workflow): instance Workflow page in the admin panel`.

---

### Task 9: Changelist and PO rationale

**Files:**

- Modify: the PR description (no repo file).

- [ ] **Step 1: Write the changelist**: added the catalog, the `WorkflowSetting` table, the `workflow_settings` flag, the rollup and auto-close reads, the two APIs and the two pages.

- [ ] **Step 2: Add the Persian PO rationale**: ادمین سراسری می‌تواند پیش‌فرض اتوماسیون‌ها را تعیین کند؛ ادمین هر workspace می‌تواند در محدودهٔ مجاز همان را برای تیمش تنظیم کند؛ قانون مسدودیت ثابت است.

- [ ] **Step 3: Run the whole verification set**: `pytest` on Task 1–6 files, the rollup and auto-close suites, `vitest` for Task 7 and 8, `makemigrations --check`, `pnpm check:types` for web and admin.

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-12-21-workflow-settings.md`. Please review the plan. Does it capture what you want?
