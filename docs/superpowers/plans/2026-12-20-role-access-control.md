# Role access control Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the instance owner set an instance-wide ceiling per role (Admin, Manager, Member, Guest) for a fixed list of configurable capabilities in god-mode, and let each workspace admin restrict below that ceiling, behind the feature flag `role_access_matrix`.

**Architecture:** A code registry defines the configurable capabilities and their baseline per role (today's behaviour). Two tables store the instance ceiling and the workspace restrictions. One service function computes the effective rule (`instance AND workspace`, admin floor, flag off = baseline). `allow_permission` and a few guard functions call that service for configurable capabilities only; all other endpoints keep their current role lists. The web reads the user's effective capabilities from one endpoint to hide controls.

**Tech Stack:** Django / DRF (apps/api, `plane.billing`, `plane.db`), React Router + SWR (apps/admin god-mode, apps/web), pytest (contract and unit tests), vitest for web components.

**Spec:** [docs/superpowers/specs/2026-12-20-role-access-control-design.md](../specs/2026-12-20-role-access-control-design.md)

## Global Constraints

- Feature flag `role_access_matrix` is registered in `apps/api/plane/billing` in the same change that introduces the feature (AGENTS.md). Plan granted for every plan.
- Ports: only the 3xxx family for anything the repo starts. Never 8xxx.
- Every new user-facing string in all 24 locales, in both locale folders (see the locale note in memory: copies must go to both folders or keys show raw).
- Every capability change has a test, including the off case (AGENTS.md "Testing").
- Backend tests run with `docker compose -f docker-compose-test.yml run --rm --build api-tests pytest <path>` (AGENTS.md). Frontend checks: `pnpm check`.
- The admin role row of every capability is fixed to allowed. It cannot be stored as false.
- No `git commit` or `git push` until the user approves the change set. Steps marked "Stop" are for the user to review.

## Review Focus

1. Admin row set to false through the API. Expected: refused with 400, the stored value stays true. (Task 6)
2. Workspace row set to true above the instance ceiling. Expected: refused with 400, nothing stored. (Task 7)
3. Flag off for a workspace's plan. Expected: baseline behaviour, no 500, editors hidden. (Tasks 4, 5, 9)
4. Restricted guest (view-all off) using a configurable capability. Expected: the existing guest rule still applies, the capability cannot widen it. (Task 5)
5. Manager flag off. Expected: manager treated as member for every configurable capability, as the manager spec says. (Tasks 4, 5)

Each line above gets its test in the task named.

---

### Task 1: Capability registry and baseline

**Files:**

- Create: `apps/api/plane/utils/access_policy.py`
- Test: `apps/api/plane/tests/unit/utils/test_access_policy_baseline.py`

**Interfaces:**

- Produces:
  - `class Capability` with string constants: `WORK_ITEM_DELETE`, `WORK_ITEM_CANCEL_ESTIMATE`, `WORK_ITEM_RENAME`, `INTAKE_DECIDE`, `INTAKE_WITHDRAW_OWN`, `TIME_LOG_EDIT_OTHERS`, `PROJECT_CREATE`, `WORKSPACE_INVITE`, `WORKSPACE_THEME_MANAGE`, `PAGE_DELETE`. Values are the dotted codes from the spec.
  - `CAPABILITIES: tuple[str, ...]` (the ten codes, in that order).
  - `BASELINE: dict[str, dict[int, bool]]` keyed by capability then by `ROLE` value (20, 18, 15, 5). Values = the baseline matrix in the spec, with the five excess rows kept at today's behaviour.
  - `def baseline_allowed(capability: str, role: int) -> bool`

- [ ] **Step 1: Write the failing test**

Test name `test_baseline_matches_spec_table` asserts, for each capability, the four baseline values listed in the spec's matrix (e.g. `baseline_allowed(Capability.WORK_ITEM_DELETE, ROLE.MANAGER.value) is True`, `baseline_allowed(Capability.WORK_ITEM_DELETE, ROLE.MEMBER.value) is False`). Also `test_every_capability_has_all_roles`: every code in `CAPABILITIES` has keys 20, 18, 15, 5.

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose -f docker-compose-test.yml run --rm --build api-tests pytest plane/tests/unit/utils/test_access_policy_baseline.py -v`
Expected: FAIL, `ModuleNotFoundError: plane.utils.access_policy`

- [ ] **Step 3: Implement the registry in `apps/api/plane/utils/access_policy.py`**

Plain constants and one dict literal. Role values come from `plane.db.models.project.ROLE`. No database access in this module.

- [ ] **Step 4: Run test to verify it passes**

Same command. Expected: PASS.

- [ ] **Step 5: Stop**

---

### Task 2: Policy tables

**Files:**

- Create: `apps/api/plane/db/models/access_policy.py`
- Modify: `apps/api/plane/db/models/__init__.py` (export both models)
- Create: `apps/api/plane/db/migrations/0157_access_policy.py` (generated with `makemigrations`, then renamed to this name)
- Test: `apps/api/plane/tests/unit/models/test_access_policy_model.py`

**Interfaces:**

- Produces:
  - `InstanceAccessPolicy(BaseModel)`: `capability: CharField(max_length=64)`, `role: IntegerField` (choices 20, 18, 15, 5), `allowed: BooleanField(default=True)`. `UniqueConstraint(fields=["capability", "role"])`.
  - `WorkspaceAccessPolicy(BaseModel)`: `workspace: ForeignKey(Workspace)`, `capability`, `role`, `allowed`. `UniqueConstraint(fields=["workspace", "capability", "role"])`.
- Consumes: `plane.utils.access_policy.CAPABILITIES` (Task 1) for valid codes in `clean()`.

- [ ] **Step 1: Write the failing test**

Test `test_instance_policy_rejects_duplicate_pair` creates two rows with the same capability and role and expects `IntegrityError`. Test `test_workspace_policy_rejects_unknown_capability` calls `full_clean()` with capability `"not.a.code"` and expects `ValidationError`.

- [ ] **Step 2: Run test to verify it fails**

Run the test file in the api-tests container. Expected: FAIL, model not defined.

- [ ] **Step 3: Implement the models and generate the migration**

Create the models, export them, run `makemigrations db --name access_policy` inside the container, rename the file to `0157_access_policy.py`.

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS.

- [ ] **Step 5: Stop**

---

### Task 3: Feature flag registration

**Files:**

- Create: `apps/api/plane/billing/migrations/0041_register_role_access_matrix_flag.py`
- Test: `apps/api/plane/billing/tests/test_role_access_matrix_flag.py`

**Interfaces:**

- Produces: `CODE = "role_access_matrix"` (the constant `ROLE_ACCESS_MATRIX_FLAG_CODE` in `plane/billing/services/entitlements.py`, next to `PROJECT_MANAGER_ROLE_FLAG_CODE`).

- [ ] **Step 1: Write the failing test**

`test_flag_granted_to_every_plan`: after migrations, the `FeatureFlag` with code `role_access_matrix` exists and a `PlanFeatureFlag` with `is_enabled=True` exists for every `Plan`.
`test_flag_off_gives_baseline`: with the catalogue row active but the workspace not switched on, `has_feature(workspace, "role_access_matrix")` is False.

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL, flag not registered.

- [ ] **Step 3: Implement the migration**

Follow `0037_register_project_manager_role_flag.py` exactly. The catalogue row starts inactive, as 0037 and 0040 do; **decision for the user**: see Open decisions. Add the constant to `entitlements.py`.

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS.

- [ ] **Step 5: Stop**

---

### Task 4: Effective rule service

**Files:**

- Modify: `apps/api/plane/utils/access_policy.py` (add functions below the registry)
- Test: `apps/api/plane/tests/unit/utils/test_access_policy_effective.py`

**Interfaces:**

- Consumes: Task 1 (`baseline_allowed`), Task 2 (models), Task 3 (`ROLE_ACCESS_MATRIX_FLAG_CODE`, `has_feature`).
- Produces:
  - `def effective_allowed(workspace, capability: str, role: int, manager_enabled: bool) -> bool`
  - `def effective_map(workspace, role: int, manager_enabled: bool) -> dict[str, bool]` (all ten capabilities; used by the web endpoint in Task 7)
  - Rule, in order: if `role == 20` return True. If `role == 18` and not `manager_enabled`, treat as 15. If not `has_feature(workspace, "role_access_matrix")`, return `baseline_allowed`. Otherwise `instance_row.allowed` (default baseline when no row) AND (`workspace_row.allowed` if a row exists, else True).

- [ ] **Step 1: Write the failing tests**

A truth table test over (flag on/off) x (instance row missing/true/false) x (workspace row missing/true/false) for role 15. Separate tests: `test_admin_always_true`, `test_manager_flag_off_acts_as_member`, `test_workspace_true_does_not_exceed_instance_false`.

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL, functions not defined.

- [ ] **Step 3: Implement `effective_allowed` and `effective_map`**

Use one query per call for the instance rows and one for the workspace rows, then cache in a dict on a per-request object passed in or a module-level `lru_cache` keyed by workspace id and clear it in tests. Choose one and state it in the docstring.

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS.

- [ ] **Step 5: Stop**

---

### Task 5: Enforce configurable capabilities in the app API

**Files:**

- Modify: `apps/api/plane/app/permissions/base.py` (add optional `capability=` argument to `allow_permission`)
- Modify (use `capability=` or a guard call): `apps/api/plane/app/views/issue/base.py` (destroy, `BulkDeleteIssuesEndpoint`), `apps/api/plane/app/views/module/base.py` (destroy), `apps/api/plane/app/views/cycle/base.py` (destroy), `apps/api/plane/utils/project_roles.py` (`require_delete_rights`, `require_manager`, `guard_work_item_changes`, `guard_module_changes`, `require_creator_or_manager`, `is_project_manager` used for rename, time logs), `apps/api/plane/app/views/intake/base.py` (`partial_update`, `destroy`), `apps/api/plane/app/views/time_tracking.py` (edit of others' logs), `apps/api/plane/app/permissions/project.py` (`ProjectBasePermission` POST), `apps/api/plane/app/views/workspace/invite.py` (create), `apps/api/plane/app/views/workspace/base.py` (`WorkSpaceThemeViewSet`, which is `WorkspaceThemeViewSet` in that file), `apps/api/plane/app/permissions/page.py` (`_check_project_action_access` DELETE)
- Test: `apps/api/plane/tests/contract/app/test_role_access_matrix_app.py`

**Interfaces:**

- Consumes: Task 4 (`effective_allowed`).
- Produces: `def has_capability(user, workspace, project_id, capability: str) -> bool` in `plane/utils/access_policy.py`. It finds the user's project role (via `project_role` in `project_roles.py`) or workspace role for workspace-level capabilities, then calls `effective_allowed`.

- [ ] **Step 1: Write the failing tests**

One parametrised test over the ten capabilities and the four roles, with the flag on and an instance row set to False for one capability: the endpoint that guards it returns 403 for the restricted role and the baseline result for the rest. Plus:

- `test_restricted_guest_cannot_widen` (Review Focus 4): guest with view-all off, capability allowed for guest in ceiling, still gets 403 on another guest's issue.
- `test_manager_flag_off_acts_as_member` (Review Focus 5).
- `test_flag_off_returns_baseline_not_500` (Review Focus 3).

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL, capability not enforced.

- [ ] **Step 3: Implement**

Add the `capability=` argument to `allow_permission`: when given, the role check becomes `has_capability(...)` for the URL project or workspace. Add `has_capability` calls to the guard functions and the non-decorator places listed above. Keep non-configurable endpoints untouched. Do not change the external API in this task (Task 6).

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS. Also run the existing `apps/api/plane/tests/contract/app` suite for the touched views (the manager tests `test_project_manager_role_app.py` must still pass).

- [ ] **Step 5: Stop**

---

### Task 6: Enforce configurable capabilities in the external API

**Files:**

- Modify: `apps/api/plane/api/views/issue.py`, `apps/api/plane/api/views/module.py`, `apps/api/plane/api/views/cycle.py`, `apps/api/plane/api/views/intake.py`, `apps/api/plane/api/views/project.py`, `apps/api/plane/api/views/member.py` (only the endpoints that map to the capabilities of Task 5)
- Modify: `apps/api/plane/utils/permissions/project.py` (if the external permission class needs `capability`)
- Test: `apps/api/plane/tests/contract/api/test_role_access_matrix_api.py`

**Interfaces:**

- Consumes: Task 5 (`has_capability`, the guard functions already shared with the app API).

- [ ] **Step 1: Write the failing test**

Same parametrised shape as Task 5, against `/api/v1/...` routes, for the capabilities the external API exposes (delete, cancel/estimate, intake decide, project create, invite).

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL.

- [ ] **Step 3: Implement**

Use the same guard functions; they are already shared. Only add the call where the external view has its own check.

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS.

- [ ] **Step 5: Stop**

---

### Task 7: Instance ceiling and workspace restriction endpoints

**Files:**

- Create: `apps/api/plane/billing/api/views/access_policy.py` (instance ceiling, god-mode)
- Modify: `apps/api/plane/billing/api/urls.py` (route `admin/access-policy/`)
- Create: `apps/api/plane/app/views/workspace/access_policy.py` (workspace restriction and effective map)
- Modify: `apps/api/plane/app/urls/workspace.py` (routes `workspaces/<slug>/access-policy/` GET/PUT and `workspaces/<slug>/access/effective/` GET)
- Test: `apps/api/plane/tests/contract/app/test_access_policy_endpoints.py`, `apps/api/plane/billing/tests/test_admin_access_policy.py`

**Interfaces:**

- Consumes: Task 2 models, Task 4 `effective_map`.
- Produces:
  - `GET/PUT admin/access-policy/`: body `{"rows": [{"capability": str, "role": int, "allowed": bool}]}`. Refused with 400 if `role == 20` and `allowed` is False. Permission: billing admin permission class already used by `admin/feature-flags/`.
  - `GET/PUT workspaces/<slug>/access-policy/`: same body. Refused with 400 if `allowed` is True and the instance row is False. Permission: workspace admin (`WorkSpaceAdminPermission` is wrong here, because it admits members; use `allow_permission([ROLE.ADMIN], level="WORKSPACE")`).
  - `GET workspaces/<slug>/access/effective/` returns `{"capabilities": {code: bool}}` for the caller. Permission: any active workspace member.

- [ ] **Step 1: Write the failing tests**

`test_admin_row_cannot_be_disabled` (Review Focus 1), `test_workspace_cannot_exceed_ceiling` (Review Focus 2), `test_member_cannot_put_workspace_policy`, `test_effective_endpoint_for_member_reports_baseline`.

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL, routes 404.

- [ ] **Step 3: Implement the views and routes**

Use the existing billing admin permission classes for the instance endpoint. Serializers validate the body against `CAPABILITIES` and the four roles.

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS.

- [ ] **Step 5: Stop**

---

### Task 8: God-mode editor (apps/admin)

**Files:**

- Create: `apps/admin/app/(all)/(dashboard)/billing/access-policy/page.tsx`
- Modify: `apps/admin/app/routes.ts` (register `route("billing/access-policy", ...)` inside the dashboard layout, next to the feature-flags route; the route file says unregistered pages 404)
- Modify: the billing navigation that lists the feature-flags tab (add the new tab)
- Modify: `packages/services` (add `BillingService.getAccessPolicy` and `updateAccessPolicy`, calling the Task 7 endpoint)
- Test: `apps/admin/app/(all)/(dashboard)/billing/access-policy/page.test.tsx`

**Interfaces:**

- Consumes: Task 7 `admin/access-policy/` endpoint.
- Produces: a matrix with rows = capabilities, columns = Admin, Manager, Member, Guest, a switch per cell. Admin column disabled and always on.

- [ ] **Step 1: Write the failing test**

Render the page with a mocked service response; expect the Admin column switches disabled; toggling a Member cell calls `updateAccessPolicy` with the changed row only.

- [ ] **Step 2: Run test to verify it fails**

Run: `pnpm turbo run test --filter=admin`. Expected: FAIL.

- [ ] **Step 3: Implement the page**

Follow `billing/feature-flags/page.tsx` for layout, SWR and error handling. Port 3001 for the dev server (AGENTS.md).

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS. Then `pnpm check:types --filter=admin`.

- [ ] **Step 5: Stop**

---

### Task 9: Workspace settings editor and hidden controls (apps/web)

**Files:**

- Create: `apps/web/app/(all)/[workspaceSlug]/(settings)/settings/(workspace)/access/page.tsx`
- Modify: the workspace settings navigation (add the "access" item next to members)
- Create: `apps/web/hooks/use-effective-capabilities.ts` (SWR on `workspaces/<slug>/access/effective/`)
- Modify (hide controls for configurable capabilities only): the delete work item action, bulk delete action, rename title field, intake accept/decline controls, project create button, workspace invite modal role choices, theme settings, page delete action. Use `hasCapability(code)` from the hook; keep existing checks as the fallback when the flag is off.
- Test: `apps/web/hooks/use-effective-capabilities.test.ts`, `apps/web/app/.../access/page.test.tsx`

**Interfaces:**

- Consumes: Task 7 workspace endpoints.
- Produces: `useEffectiveCapabilities(workspaceSlug: string): { hasCapability(code: string): boolean; isLoading: boolean }`.

- [ ] **Step 1: Write the failing tests**

Hook returns false for a capability the server reports false; the workspace editor disables cells above the instance ceiling; with the flag off the editor is not rendered.

- [ ] **Step 2: Run test to verify it fails**

Run: `pnpm turbo run test --filter=web -- use-effective-capabilities`. Expected: FAIL.

- [ ] **Step 3: Implement**

Use `@makeplane/propel` components, not raw HTML, per AGENTS.md.

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS. Then `pnpm check`.

- [ ] **Step 5: Stop**

---

### Task 10: Locale strings (24 locales, both folders)

**Files:**

- Modify: the JSON files under `packages/i18n/src/locales/<locale>/` (all 24 locales) and the second locale folder listed in the memory note (verify exact path with `ls` first).

**Interfaces:**

- Produces: keys used by Task 8 and Task 9, under one namespace (for example `access_policy.*`), with the same key set in every locale.

- [ ] **Step 1: Write the failing test**

A test that every locale has the same keys as `en` and that no value is empty. Name: `test_all_locales_have_access_policy_keys`.

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL, keys missing.

- [ ] **Step 3: Add the keys**

Use the `translate` skill for the translations (it enforces do-not-translate terms and plural forms). Copy to both locale folders.

- [ ] **Step 4: Run test to verify it passes**

Expected: PASS.

- [ ] **Step 5: Stop**

---

### Task 11: Changelist, PO rationale and full verification

**Files:**

- Create: `docs/superpowers/plans/2026-12-20-role-access-control-changelist.md`

**Interfaces:** none.

- [ ] **Step 1: Run the full backend suite**

Run: `docker compose -f docker-compose-test.yml up --build --abort-on-container-exit --exit-code-from api-tests`
Expected: exit 0.

- [ ] **Step 2: Run frontend checks**

Run: `pnpm check`. Expected: no errors.

- [ ] **Step 3: Write the changelist**

List added, changed and removed items, and a Persian PO rationale of two or three short lines (AGENTS.md "Feature Delivery & Changelog").

- [ ] **Step 4: Stop**

Report the changelist and test output to the user. Do not commit until they approve.

---

## Open decisions (for the user, before Task 3 and Task 5)

1. **Flag catalogue row active or inactive.** `has_feature` returns False for an inactive row. Plan default: inactive, granted to every plan, as in migrations 0037 and 0040. The owner then switches it on in god-mode. Confirm, or say "active by default" and the workspace switch-on rule also applies.
2. **The five excess items in the spec.** Plan default: no behaviour change. Their baseline stays today's behaviour, and the owner tightens them in god-mode. Confirm, or name the ones to remove now.
3. **Capability list (v1).** As in the spec. Confirm.
4. **God-mode text language.** The admin app's feature-flags page writes Persian text directly. Plan default: follow that page for the admin editor and use i18n keys only for the web (Task 10). Confirm.
