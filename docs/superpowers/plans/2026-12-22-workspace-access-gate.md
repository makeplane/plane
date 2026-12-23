# Workspace Access Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every workspace a 14-day trial with all features, then lock it completely if it has never paid, keeping paid and expired-paid workspaces on their plan or the free plan.

**Architecture:** The access state is computed on read from `Workspace.trial_started_at` and the workspace's subscriptions, in `plane/billing/services/entitlements.py`. A check in the shared `initial()` of `BaseAPIView` and `BaseViewSet` refuses locked workspaces with `403 workspace_locked`, unless the view is marked `workspace_access_exempt`. The web reads a status endpoint and shows a lockout view outside the billing page.

**Tech Stack:** Django 5 + DRF (`apps/api`, pytest), React Router + SWR + TypeScript (`apps/web`, vitest), i18n JSON in `packages/i18n`.

**Spec:** `docs/superpowers/specs/2026-12-22-workspace-access-gate-design.md`

## Global Constraints

- Trial length: `TRIAL_DAYS = 14`, counted from `Workspace.trial_started_at`. The trial is active while `now < trial_started_at + 14 days`.
- Kill switch: setting `WORKSPACE_ACCESS_GATE_ENABLED`, default on. When off, the state is `paid`, nothing is refused, and feature checks use the plan as before.
- State values, exactly: `trial`, `paid`, `free`, `locked`.
- Refusal: HTTP `403` with body `{"error_code": "workspace_locked", "error": "..."}`.
- Status endpoint: `GET /api/workspaces/<slug>/access-status/`, response `{"state", "trial_ends_at", "is_admin"}`.
- No `FeatureFlag` row for the gate.
- "Ever paid": any `Subscription` whose plan code is not `free`, where `workspace` is this workspace or `user` is the workspace owner.
- Migrations: new migration `db/migrations/0160_workspace_trial_started_at.py`. Renumber if another branch has taken 0160.
- Every new user-facing text is added to `packages/i18n/src/locales/{en,fa}/` and copied to `packages/i18n/locales/{en,fa}/` (the built folder the app reads).

## Review Focus

1. Exactly 14 days after the trial start: the workspace is no longer in trial. Test: `trial_started_at` at `now - 14 days` gives `is_in_trial` False.
2. A paid subscription that ends at this instant: it stops counting as paid, and an ever-paid workspace moves to `free`, not `locked`. Test in the state matrix.
3. Anonymous request to a gated endpoint or to the status endpoint: `401`, never `403 workspace_locked`. Test on both.
4. Unknown workspace slug on a gated endpoint: `404`, never `500`. Test.
5. A locked workspace admin can still reach the payment and billing endpoints. Test on a billing endpoint while locked.

---

### Task 1: Settings and trial helpers

**Files:**

- Modify: `apps/api/plane/settings/common.py` (add setting)
- Modify: `apps/api/plane/settings/test.py` (disable gate for the existing suite)
- Create: `apps/api/plane/billing/services/access.py`
- Test: `apps/api/plane/billing/tests/test_workspace_access_trial.py`

**Interfaces:**

- Produces (`access.py`): `TRIAL_DAYS: int = 14`; `gate_enabled() -> bool` (reads `settings.WORKSPACE_ACCESS_GATE_ENABLED` at call time); `trial_ends_at(workspace) -> datetime`; `is_in_trial(workspace, now: datetime | None = None) -> bool`.
- `access.py` imports nothing from `entitlements.py`, so `entitlements.py` can import it without a cycle.

- [ ] **Step 1: Write the failing test**

```python
def test_trial_is_active_until_exactly_fourteen_days(workspace):
    workspace.trial_started_at = NOW - timedelta(days=14) + timedelta(seconds=1)
    assert is_in_trial(workspace, now=NOW) is True

def test_trial_is_over_at_exactly_fourteen_days(workspace):
    workspace.trial_started_at = NOW - timedelta(days=14)
    assert is_in_trial(workspace, now=NOW) is False
```

- [ ] **Step 2: Run to verify it fails**

Run: `docker compose -f docker-compose-test.yml run --rm --build api-tests pytest plane/billing/tests/test_workspace_access_trial.py -v`
Expected: FAIL with `ModuleNotFoundError: plane.billing.services.access`

- [ ] **Step 3: Implement `access.py`, the setting, and the test-settings override**

`common.py`: `WORKSPACE_ACCESS_GATE_ENABLED = os.environ.get("WORKSPACE_ACCESS_GATE_ENABLED", "1") == "1"`.
`test.py`: `WORKSPACE_ACCESS_GATE_ENABLED = os.environ.get("WORKSPACE_ACCESS_GATE_ENABLED", "0") == "1"`, so the existing billing suite keeps its behaviour by default and Task 11 can turn the gate on from the environment. Dedicated tests enable it with `override_settings`.
`access.py`: the constants and functions from Interfaces. `is_in_trial` compares with `trial_ends_at(workspace)` and uses `timezone.now()` when `now` is None.

- [ ] **Step 4: Run to verify it passes**

Run the same command. Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/settings/common.py apps/api/plane/settings/test.py apps/api/plane/billing/services/access.py apps/api/plane/billing/tests/test_workspace_access_trial.py
git commit -m "feat(billing): trial window helpers and access gate setting"
```

---

### Task 2: `Workspace.trial_started_at`

**Files:**

- Modify: `apps/api/plane/db/models/workspace.py`
- Create: `apps/api/plane/db/migrations/0160_workspace_trial_started_at.py`
- Test: `apps/api/plane/billing/tests/test_workspace_access_trial.py` (add)

**Interfaces:**

- Produces: `Workspace.trial_started_at = models.DateTimeField(default=timezone.now, verbose_name="Trial Started At")`.

- [ ] **Step 1: Write the failing test**

```python
def test_new_workspace_starts_its_trial_now(workspace):
    assert abs((workspace.trial_started_at - timezone.now()).total_seconds()) < 60
```

- [ ] **Step 2: Run to verify it fails**

Run the test command above. Expected: FAIL with `AttributeError: 'Workspace' object has no attribute 'trial_started_at'`

- [ ] **Step 3: Add the field and the migration**

The migration is `AddField` with `default=django.utils.timezone.now`. Django evaluates a callable default once for the whole `AddField`, so every existing row gets the migration time. That gives the release-day backfill from the spec, with no separate data step.

- [ ] **Step 4: Run to verify it passes, and check the migration**

Run the test command. Then run: `docker compose -f docker-compose-test.yml run --rm api-tests python manage.py makemigrations --check --dry-run`
Expected: test PASS; makemigrations reports "No changes detected".

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/db/models/workspace.py apps/api/plane/db/migrations/0160_workspace_trial_started_at.py apps/api/plane/billing/tests/test_workspace_access_trial.py
git commit -m "feat(db): workspace trial start date, backfilled to release day"
```

---

### Task 3: The access state

**Files:**

- Modify: `apps/api/plane/billing/services/entitlements.py`
- Test: `apps/api/plane/billing/tests/test_workspace_access_state.py`

**Interfaces:**

- Consumes: `access.gate_enabled`, `access.is_in_trial`; existing `resolve_workspace_plan`, `FREE_PLAN_CODE`, `Subscription`.
- Produces: `WORKSPACE_STATE_TRIAL = "trial"`, `WORKSPACE_STATE_PAID = "paid"`, `WORKSPACE_STATE_FREE = "free"`, `WORKSPACE_STATE_LOCKED = "locked"`; `workspace_access_state(workspace) -> str`; `has_ever_paid(workspace) -> bool`.

Resolution order inside `workspace_access_state`:

1. Gate off: `paid`.
2. In trial: `trial`.
3. Resolved plan is not free: `paid`.
4. `has_ever_paid`: `free`.
5. Otherwise `locked`.

- [ ] **Step 1: Write the failing tests (state matrix)**

Parametrise over these cases, each with `override_settings(WORKSPACE_ACCESS_GATE_ENABLED=True)`:

- New workspace: `trial`.
- Trial over, active paid subscription for the workspace: `paid`.
- Trial over, paid subscription ending exactly now: `free` (Review Focus 2).
- Trial over, owner has a paid subscription for another workspace: `paid`.
- Trial over, never paid: `locked`.
- Gate off, never paid, trial over: `paid`.

Build subscriptions with the same helper used in `plane/billing/tests/test_free_plan.py`. Do not write a new helper.

- [ ] **Step 2: Run to verify it fails**

Run: `docker compose -f docker-compose-test.yml run --rm api-tests pytest plane/billing/tests/test_workspace_access_state.py -v`
Expected: FAIL with `ImportError: cannot import name 'workspace_access_state'`

- [ ] **Step 3: Implement**

Add the constants, `has_ever_paid(workspace)` (a query on `Subscription` where `Q(workspace=workspace) | Q(user_id=workspace.owner_id)`, excluding plan code `free`), and `workspace_access_state(workspace)` in the order above.

- [ ] **Step 4: Run to verify it passes**

Run the same command. Expected: PASS (6 cases).

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/billing/services/entitlements.py apps/api/plane/billing/tests/test_workspace_access_state.py
git commit -m "feat(billing): workspace access state (trial, paid, free, locked)"
```

---

### Task 4: Trial grants every feature

**Files:**

- Modify: `apps/api/plane/billing/services/entitlements.py` (`has_feature`, `feature_limit`)
- Test: `apps/api/plane/billing/tests/test_workspace_access_trial_features.py`

**Interfaces:**

- Consumes: `workspace_access_state`, `WORKSPACE_STATE_TRIAL`.
- Behaviour: when the state is `trial`, `has_feature(ws, code)` is true for any active `FeatureFlag` with that code, and `feature_limit(ws, code)` returns `None` (no limit). Outside trial, the existing plan-based result is returned unchanged.

- [ ] **Step 1: Write the failing tests**

- In trial, a flag that no plan grants: `has_feature` is True.
- In trial, a number flag: `feature_limit` is `None`.
- Trial over, never paid: `has_feature` is False for the same flag (the plan result).
- Inactive flag in trial: `has_feature` is False.

- [ ] **Step 2: Run to verify it fails**

Run: `docker compose -f docker-compose-test.yml run --rm api-tests pytest plane/billing/tests/test_workspace_access_trial_features.py -v`
Expected: FAIL on the first trial case (`has_feature` returns False).

- [ ] **Step 3: Implement**

At the top of `has_feature` and `feature_limit`, after the `workspace is None` guard: if `gate_enabled()` and the state is `trial`, return the trial result as described. Keep the existing order of checks for every other case.

- [ ] **Step 4: Run to verify it passes**

Run the same command, then the whole billing suite with the gate off (the test-settings default): `docker compose -f docker-compose-test.yml run --rm api-tests pytest plane/billing -q`
Expected: the new tests PASS, and the existing billing suite stays green.

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/billing/services/entitlements.py apps/api/plane/billing/tests/test_workspace_access_trial_features.py
git commit -m "feat(billing): trial grants every active feature with no limit"
```

---

### Task 5: Refuse locked workspaces in the base views

**Files:**

- Create: `apps/api/plane/app/permissions/workspace_access.py`
- Modify: `apps/api/plane/app/views/base.py` (`BaseAPIView.initial`, `BaseViewSet.initial`)
- Test: `apps/api/plane/app/tests/unit/test_workspace_access_gate.py`

**Interfaces:**

- Produces: `workspace_access_refusal(view, request, kwargs) -> str | None`. It returns `None` when the gate is off, the view has `workspace_access_exempt = True`, the URL has no `slug` or `workspace_slug`, or the slug matches no workspace. Otherwise it returns the refusal message when the state is `locked`.
- Class attribute on both base classes: `workspace_access_exempt: bool = False`.

- [ ] **Step 1: Write the failing tests**

- Locked workspace, member `GET` on a workspace endpoint: `403`, body `error_code == "workspace_locked"`.
- Same request in trial: `200`.
- Locked workspace, view with `workspace_access_exempt = True`: not refused.
- Locked workspace, `POST` and `GET` both refused.
- Review Focus 3: anonymous request to a locked workspace endpoint: `401`.
- Review Focus 4: unknown slug: `404`.

- [ ] **Step 2: Run to verify it fails**

Run: `docker compose -f docker-compose-test.yml run --rm api-tests pytest plane/app/tests/unit/test_workspace_access_gate.py -v`
Expected: FAIL, the locked request returns 200.

- [ ] **Step 3: Implement**

Define `WorkspaceLocked(APIException)` in `workspace_access.py`, with `status_code = 403` and `detail = {"error_code": "workspace_locked", "error": <message>}`. In both `initial()` methods, call `super().initial(...)` first, so authentication and permissions run first. Then call `workspace_access_refusal`, and if it returns a refusal, raise `WorkspaceLocked`. DRF renders it as the `403` body in the Global Constraints.

- [ ] **Step 4: Run to verify it passes**

Run the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/app/permissions/workspace_access.py apps/api/plane/app/views/base.py apps/api/plane/app/tests/unit/test_workspace_access_gate.py
git commit -m "feat(app): refuse locked workspaces in base API views"
```

---

### Task 6: Mark the billing views exempt

**Files:**

- Modify: each billing workspace view class under `apps/api/plane/billing/api/views/` whose URL has `<slug:slug>`.
- Test: `apps/api/plane/billing/tests/test_workspace_access_exempt.py`

**Interfaces:**

- Each such class gets `workspace_access_exempt = True`.

- [ ] **Step 1: Write the failing test**

Enumerate the URL patterns under `billing/api/urls.py` with a `slug` kwarg. For each, assert the resolved view class has `workspace_access_exempt is True`.

- [ ] **Step 2: Run to verify it fails**

Run: `docker compose -f docker-compose-test.yml run --rm api-tests pytest plane/billing/tests/test_workspace_access_exempt.py -v`
Expected: FAIL, listing the classes that are not yet exempt.

- [ ] **Step 3: Implement**

Add `workspace_access_exempt = True` to each listed class. Include the entitlement, free-plan, checkout, invoice and payment views. Do not mark anything outside `billing/`.

- [ ] **Step 4: Run to verify it passes, and check a locked admin can pay**

Run the test command. Add one test: a locked workspace admin calls the entitlement endpoint and gets `200`. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/billing/api/views apps/api/plane/billing/tests/test_workspace_access_exempt.py
git commit -m "feat(billing): keep payment endpoints open for locked workspaces"
```

---

### Task 7: Sweep test over every workspace URL

**Files:**

- Test: `apps/api/plane/app/tests/unit/test_workspace_access_sweep.py`

**Interfaces:**

- The test walks `django.urls.get_resolver()`. For each pattern with a `slug` or `workspace_slug` kwarg, it resolves the callback to its view class (`view_class` for function-style views, `cls` for viewsets). It fails if the class is not a subclass of `BaseAPIView` or `BaseViewSet` and does not set `workspace_access_exempt = True`.

- [ ] **Step 1: Write the test**

The test collects every failing URL pattern name and asserts the list is empty, printing the names when it is not.

- [ ] **Step 2: Run to verify it fails or passes**

Run: `docker compose -f docker-compose-test.yml run --rm api-tests pytest plane/app/tests/unit/test_workspace_access_sweep.py -v`
Expected: if any workspace view does not extend the base classes, the test lists it. Fix each listed view in the same task: either move it onto a base class or mark it exempt with a reason. Re-run until PASS.

- [ ] **Step 3: Commit**

```bash
git add apps/api/plane/app/tests/unit/test_workspace_access_sweep.py
git commit -m "test(app): every workspace-scoped URL passes through the access gate"
```

---

### Task 8: Access status endpoint

**Files:**

- Create: `apps/api/plane/app/views/workspace/access_status.py`
- Modify: `apps/api/plane/app/urls/workspace.py` (add `workspaces/<str:slug>/access-status/`, name `workspace-access-status`)
- Test: `apps/api/plane/app/tests/unit/test_workspace_access_status.py`

**Interfaces:**

- Consumes: `workspace_access_state`, `trial_ends_at`, `gate_enabled`.
- `WorkspaceAccessStatusEndpoint(BaseAPIView)` with `workspace_access_exempt = True` and `get(self, request, slug)`.
- Response `200`: `{"state": str, "trial_ends_at": ISO-8601 string or null, "is_admin": bool}`. When the gate is off, `state` is `paid` and `trial_ends_at` is `null`.
- Non-members get `403` with no state in the body.

- [ ] **Step 1: Write the failing tests**

- Member in trial: `state == "trial"`, `trial_ends_at` set, `is_admin` False.
- Admin, locked: `state == "locked"`, `is_admin` True.
- Gate off: `state == "paid"`.
- Non-member: `403`.
- Anonymous: `401`.

- [ ] **Step 2: Run to verify it fails**

Run: `docker compose -f docker-compose-test.yml run --rm api-tests pytest plane/app/tests/unit/test_workspace_access_status.py -v`
Expected: FAIL with `404` on the route.

- [ ] **Step 3: Implement**

The endpoint checks active membership with `WorkspaceMember`, then returns the response above. `is_admin` is true when the member's role is `ROLE.ADMIN`.

- [ ] **Step 4: Run to verify it passes**

Run the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/api/plane/app/views/workspace/access_status.py apps/api/plane/app/urls/workspace.py apps/api/plane/app/tests/unit/test_workspace_access_status.py
git commit -m "feat(app): workspace access status endpoint"
```

---

### Task 9: Web service and status hook

**Files:**

- Create: `apps/web/services/workspace-access.service.ts`
- Create: `apps/web/hooks/use-workspace-access.ts`
- Test: `apps/web/services/workspace-access.service.test.ts`

**Interfaces:**

- Produces: `type TWorkspaceAccessState = "trial" | "paid" | "free" | "locked"`; `type TWorkspaceAccessStatus = { state: TWorkspaceAccessState; trial_ends_at: string | null; is_admin: boolean }`; `class WorkspaceAccessService extends APIService { getStatus(workspaceSlug: string): Promise<TWorkspaceAccessStatus> }` (GET `/api/workspaces/${slug}/access-status/`, same error pattern as `workflow-settings.service.ts`).
- `useWorkspaceAccess(workspaceSlug: string)` returns the SWR result for the status, keyed by the slug.

- [ ] **Step 1: Write the failing test**

Mock the API call and assert `getStatus` returns the parsed body. Assert the hook key includes the slug.

- [ ] **Step 2: Run to verify it fails**

Run: `pnpm --filter web exec vitest run services/workspace-access.service.test.ts`
Expected: FAIL, module not found.

- [ ] **Step 3: Implement**

Follow the structure of `apps/web/services/workflow-settings.service.ts`.

- [ ] **Step 4: Run to verify it passes**

Run the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/web/services/workspace-access.service.ts apps/web/hooks/use-workspace-access.ts apps/web/services/workspace-access.service.test.ts
git commit -m "feat(web): workspace access status service and hook"
```

---

### Task 10: Lockout view and layout gate

**Files:**

- Create: `apps/web/components/workspace/access-locked-view.tsx`
- Modify: `apps/web/app/(all)/[workspaceSlug]/layout.tsx` (render the lockout view in place of `<Outlet />` when locked, except on the billing route)
- Modify: `packages/i18n/src/locales/en/` and `fa/` (new keys: lockout title, body, trial ends, pay action, member message), then copy the same two files to `packages/i18n/locales/en/` and `fa/`.
- Test: `apps/web/components/workspace/access-locked-view.test.tsx`

**Interfaces:**

- `AccessLockedView({ workspaceSlug: string; isAdmin: boolean })`. Admins see a link to `/${workspaceSlug}/settings/billing`. Members see the message only.
- The layout renders `<Outlet />` unless the status is `locked` and the current path does not end with `/settings/billing`.

- [ ] **Step 1: Write the failing tests**

- Admin sees the billing link.
- Member does not see the billing link.
- The layout shows the lockout view for a locked status on a normal route, and the billing route still renders its outlet.

- [ ] **Step 2: Run to verify it fails**

Run: `pnpm --filter web exec vitest run components/workspace/access-locked-view.test.tsx`
Expected: FAIL, module not found.

- [ ] **Step 3: Implement**

Add the view and the layout gate. Add the i18n keys to both `src/locales` files and copy them to the `locales` folder, as `memory/i18n-two-locale-folders.md` requires. Then run `pnpm --filter @plane/i18n run check:sync` (or the package's `sync:check` script), and check the new keys are present in both folders.

- [ ] **Step 4: Run to verify it passes**

Run the same command, then `pnpm --filter web check:types`. Expected: PASS, and no type errors.

- [ ] **Step 5: Commit**

```bash
git add apps/web/components/workspace apps/web/app/\(all\)/\[workspaceSlug\]/layout.tsx packages/i18n/src/locales packages/i18n/locales
git commit -m "feat(web): lockout view for locked workspaces"
```

---

### Task 11: Full verification

**Files:** none changed.

- [ ] **Step 1: Run the API suite for billing and the new tests**

Run: `docker compose -f docker-compose-test.yml run --rm api-tests pytest plane/billing plane/app/tests/unit -q`
Expected: all PASS.

- [ ] **Step 2: Run the API suite with the gate on**

Run: `docker compose -f docker-compose-test.yml run --rm -e WORKSPACE_ACCESS_GATE_ENABLED=1 api-tests pytest plane/billing/tests/test_workspace_access_state.py plane/billing/tests/test_workspace_access_trial_features.py plane/app/tests/unit/test_workspace_access_gate.py -q`
Expected: PASS.

- [ ] **Step 3: Run the web tests and the type check**

Run: `pnpm --filter web exec vitest run` and `pnpm --filter web check:types`
Expected: PASS.

- [ ] **Step 4: Check the migration**

Run: `docker compose -f docker-compose-test.yml run --rm api-tests python manage.py makemigrations --check --dry-run`
Expected: "No changes detected".

- [ ] **Step 5: Report**

Report each command and its result, with the commit list for the branch.
