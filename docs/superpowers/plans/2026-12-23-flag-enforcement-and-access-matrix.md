# Flag enforcement and access matrix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Every plan-wide feature flag is enforceable, and ten more permissions are configurable in the role access matrix.

**Architecture:** A view states `feature_flag`; the base views refuse in `initial()`. New capabilities join `plane/utils/access_policy.py` with today's behaviour as baseline.

**Tech Stack:** Django/DRF, pytest (docker compose test stack), React (web, admin).

**Spec:** docs/superpowers/specs/2026-12-23-flag-enforcement-and-access-matrix-design.md

## Global Constraints

- New flags ship inactive and granted to every plan.
- A missing or inactive flag row allows everything.
- Every gate and capability has an off-case test.
- "Projia" in new user-facing text; server refusal messages are Persian.
- Tests: `docker compose -f docker-compose-test.yml run --rm api-tests pytest <files> -q`.

## Review Focus

- A granted `project.members.manage` must not let anyone promote themselves or add someone at or above their role.
- A narrowed `work_item.delete` must stay narrowed for cycles and modules after the split.
- With every flag row inactive, no existing request changes.
- A locked or unauthenticated caller still gets the earlier refusal, not the feature refusal.
- Matrix off: the external API behaves exactly as before.

---

### Task 1: New plans get every plan-wide flag; admin lists all flags

**Files:** `billing/signals.py`, `billing/api/views/admin_views.py`, tests `billing/tests/test_default_flag_grants_on_new_plan.py`, `billing/tests/test_admin_flag_list.py`.

- [ ] Test `test_every_catalogue_flag_is_granted_to_new_plans`: every `*_FLAG_CODE` in entitlements except `PROJECT_LIMIT_FLAG_CODE`, plus `design_system`, `design_system_template`, `analytic`, `home_tabs`, `workflow_settings`, is in `DEFAULT_ON_FOR_NEW_PLANS`. Run: FAIL.
- [ ] Test `test_flag_list_returns_more_than_fifty`: 60 rows created, GET returns 60. Run: FAIL.
- [ ] Extend the tuple; `FeatureFlagListCreateEndpoint.get` passes `default_per_page=1000`. Run: PASS. Commit.

### Task 2: Gate mechanism and the six write features

**Interfaces:** Produces `plane.app.permissions.feature_gate.feature_gate_refusal(view, request, kwargs) -> dict | None`, `FeatureNotInPlan(APIException)`, `WRITE_METHODS = ("POST","PUT","PATCH")`; view attributes `feature_flag: str | None`, `feature_flag_methods: tuple`.

**Files:** create `app/permissions/feature_gate.py`; call it in `app/views/base.py`, `api/views/base.py`, `space/views/base.py`; set `feature_flag` on the views listed in the spec; test `tests/contract/app/test_feature_flag_gates.py`.

- [ ] Tests, parametrized over the six flags: active flag not granted → 403 `feature_not_in_plan` on a create; GET still 200; inactive flag → create allowed. Plus external API and public intake refusals. Run: FAIL.
- [ ] Implement. Run: PASS. Commit.

### Task 3: Analytics gate and web behaviour

**Files:** analytics views; `apps/web` sidebar entry and `services/api.service.ts`; helper `apps/web/helpers/feature-refusal.ts` with test.

- [ ] API test: `analytics` active and not granted → GET 403; `project-stats` stays 200. FAIL → set `feature_flag_methods` to all methods → PASS.
- [ ] Web test: `featureRefusalMessage(error, method)` returns the server message only for a refused write. FAIL → implement, toast it from the interceptor, hide the Analytics entry → PASS. Commit.

### Task 4: `external_notification_channels`

**Files:** migration `billing/migrations/0045_register_external_channels_flag.py`, entitlements, signals, `bgtasks/notification_channel_task.py`, test `billing/tests/test_external_channels_flag.py`.

- [ ] Test: active and not granted → `queue_notification_channel_logs` queues 0; granted → 1. FAIL → implement → PASS. Commit.

### Task 5: Ten capabilities in the registry

**Files:** `utils/access_policy.py`, `db/migrations/0161_split_delete_capability.py`, tests `tests/unit/utils/test_access_policy_new_capabilities.py`.

- [ ] Tests: each new code has the spec's baseline row; the migration function copies `work_item.delete` rows to `cycle.delete` and `module.delete`. FAIL → implement → PASS. Commit.

### Task 6: Enforce them

**Interfaces:** Produces in `utils/project_roles.py`: `require_delete_rights(user, project, obj, capability=Capability.WORK_ITEM_DELETE)`, `require_estimate_admin(user, project_id)`, `refuse_if_matrix_denies(user, project, capability)` (no-op while the matrix is off).

**Files:** cycle, module, issue archive, page permission, label, state, estimate, project member, teams, exporter, analytic export, workspace activity export views; external twins; test `tests/contract/app/test_new_capabilities_enforced.py`.

- [ ] Tests per capability: baseline role refused/allowed as today; matrix on with a grant → allowed; matrix on with a restriction → refused. Member-management escalation cases. External API unchanged while the matrix is off. FAIL → implement → PASS. Commit.

### Task 7: Names in both panels

**Files:** `apps/admin/i18n/admin-messages.ts`, access-policy page, `apps/web` section and all locale files in both `packages/i18n` locale folders, `packages/types` union.

- [ ] Test: admin dictionary has a label for every capability code. FAIL → add labels → PASS. Commit.

### Task 8: Verify

- [ ] Full API suite, admin and web tests, type checks, lint, format, i18n sync; browser check of the matrix page.
