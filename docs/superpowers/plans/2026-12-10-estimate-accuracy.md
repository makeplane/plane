# Estimate Accuracy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A dashboard section that shows how accurate the team's estimates are, per attribute.

**Architecture:** Pure arithmetic in `plane/utils/estimate_accuracy.py`; a view gathers the readings and applies
visibility and gating; the web section renders the response under the work item charts.

**Tech Stack:** Django/DRF, pytest; React, SWR, Vitest; `@plane/i18n`.

**Spec:** `docs/superpowers/specs/2026-12-10-estimate-accuracy-design.md`

## Global Constraints

- Measured = completed work items with both an estimate and a spend.
- Accurate: points and categories the same scale value; time and cost within 20% of the estimate.
- Percentages are whole numbers rounded half up (away from zero for negatives).
- No per-member figures.
- Flag `estimate_accuracy` (boolean, all plans); the section also needs `estimate_spend`.
- Strings in every locale of both `packages/i18n/src/locales` and `packages/i18n/locales`.
- No commits (developer commits when asked); work in the current checkout on `local-dev`.
- API tests: `docker compose -f docker-compose-test.yml run --rm api-tests pytest <path>`; add `-n 1` while
  another run holds the test database.

## Review Focus

- Time estimate 10, spend 12 → accurate; 12.01 → over; 8 → accurate; 7.99 → under (Task 1).
- Estimate `0` or a value that is not a number → "without an estimate", no division error (Task 1).
- Cost spend with an unpriced log → "without spend", never "under" (Task 2).
- Categories → verdicts by scale order, no total deviation and no average (Task 1).
- Switching the attribute → the previous attribute's figures never appear under the new name (Task 3).

## File Structure

| File                                                                        | Responsibility                                |
| --------------------------------------------------------------------------- | --------------------------------------------- |
| `apps/api/plane/utils/estimate_accuracy.py`                                 | Verdicts and figures; no database             |
| `apps/api/plane/app/views/estimate/accuracy.py`                             | Reads estimates and spend, gating, visibility |
| `apps/api/plane/billing/migrations/0031_register_estimate_accuracy_flag.py` | Flag row                                      |
| `apps/web/components/project/dashboard/accuracy/service.ts`                 | Types and request                             |
| `apps/web/components/project/dashboard/accuracy/view.tsx`                   | Presentation only                             |
| `apps/web/components/project/dashboard/accuracy/section.tsx`                | Flags, request, attribute picker              |

---

### Task 1: Accuracy arithmetic

**Files:**

- Create: `apps/api/plane/utils/estimate_accuracy.py`
- Test: `apps/api/plane/tests/unit/utils/test_estimate_accuracy.py`

**Interfaces:**

- Produces: `Reading(NamedTuple)`: `label: str`, `amount: Decimal | None`, `key: int | None`.
- Produces: `build_estimate_accuracy(estimate_type: str, items: Iterable[dict]) -> dict`. Each item is a completed
  work item `{"id", "name", "sequence_id", "estimate": Reading | None, "spend": Reading | None}`.
- Returns `completed, without_estimate, without_spend, measured, accurate, over, under` (ints; completed =
  without_estimate + without_spend + measured), `accurate_percent`, `total_deviation_percent` (int or None),
  `by_estimate: [{label, items, accurate, over, under, average_spend}]` in scale order, and
  `largest_misses: [{id, name, sequence_id, estimate, spend, deviation_percent, steps}]`, at most 5.

- [ ] **Step 1: Write the failing tests**
  - `test_time_tolerance_boundaries`: estimate 10 with spends 12, 12.01, 8, 7.99 → `accurate == 2, over == 1,
under == 1`, `accurate_percent == 50`.
  - `test_points_need_the_same_value`: (13, 13), (13, 8) → `accurate == 1, under == 1`,
    `total_deviation_percent == -19`.
  - `test_categories_compare_by_scale_order`: (S key 2, S key 2), (S key 2, L key 4) → `accurate == 1, over == 1`,
    `total_deviation_percent is None`, `average_spend is None`, miss `steps == 2`, `deviation_percent is None`.
  - `test_unmeasurable_items_are_counted_apart`: no estimate; estimate 0; estimate "XL" on points; estimate without
    spend → `completed == 4, without_estimate == 3, without_spend == 1, measured == 0, accurate_percent is None`.
  - `test_by_estimate_and_largest_misses_are_ordered`: values 13, 3, 5 → labels `["3", "5", "13"]`,
    `average_spend` of two 13-items spending 5 and 8 is `6.5`; six misses → 5 returned, biggest relative first.
- [ ] **Step 2: Run** the test file; expected: FAIL, module missing.
- [ ] **Step 3: Implement.** A reading without a positive numeric amount counts as absent for points, time and
      cost; categories need a `key`. Group `by_estimate` by estimate label, ordered by amount (categories: key).
- [ ] **Step 4: Run** it; expected: PASS.

### Task 2: Endpoint, flag and migration

**Files:**

- Create: `apps/api/plane/app/views/estimate/accuracy.py`, `billing/migrations/0031_register_estimate_accuracy_flag.py`
- Modify: `app/views/__init__.py`, `app/urls/estimate.py`, `billing/services/entitlements.py`, `billing/signals.py`
- Test: `apps/api/plane/tests/contract/app/test_estimate_accuracy_app.py`

**Interfaces:**

- Consumes: `build_estimate_accuracy`, `Reading` (Task 1); `visible_work_items`; `logged_time_amounts_by_issue`;
  `auto_cost_spend`, `can_see_auto_cost`; `SUMMED_TYPES`, `estimate_rollup_enabled`.
- Produces: `ProjectEstimateAccuracyEndpoint`, URL name `project-estimate-accuracy`, response
  `{attributes: [{id, name, type, is_primary, time_unit, currency}], selected_attribute_id, visible: bool,
project_identifier, report: <Task 1 dict> | null}`.
- Produces: `ESTIMATE_ACCURACY_FLAG_CODE = "estimate_accuracy"`, `estimate_accuracy_rejection(workspace)`, message
  `"دقت برآورد در پلن این ورک‌اسپیس فعال نیست."`; flag name `دقت برآورد`; depends on `0030_register_project_dashboard_flag`.

- [ ] **Step 1: Write the failing tests**

| Test                                                        | Setup → expected                                                                           |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| `test_compares_primary_points_with_picked_spend`            | completed item estimate 5 spend 8; unfinished item with both → `completed == 1, over == 1` |
| `test_reads_a_secondary_attribute_and_logged_time`          | time attribute (hour), `IssueEstimateValue` 4, worklog 4h → `accurate == 1`                |
| `test_leaves_out_parents_under_rollup`                      | completed parent and child, both with values → `completed == 1`                            |
| `test_partly_priced_cost_has_no_spend`                      | one priced and one unpriced log on the item → `without_spend == 1, measured == 0`          |
| `test_cost_is_hidden_from_a_member`                         | cost attribute, role 15 → `visible is False, report is None`                               |
| `test_guest_counts_only_own_items`                          | role 5, two completed items, one own → `completed == 1`                                    |
| `test_unknown_attribute_is_rejected`                        | random uuid → 400                                                                          |
| `test_no_active_attribute`                                  | → 200, `attributes == [], report is None`                                                  |
| `test_refused_without_either_flag` (parametrize both codes) | → 403, `code == "feature_not_in_plan"`                                                     |

- [ ] **Step 2: Run** them; expected: FAIL (404).
- [ ] **Step 3: Implement.** Primary values come from `Issue.estimate_point` of that estimate, others from
      `IssueEstimateValue`. Cost spend only where `uncovered_seconds == 0`. Selection and 404/400 as in
      `module_report.py`. Migration copies 0030.
- [ ] **Step 4: Run** the new tests, `plane/billing/tests`, `ruff check`; expected: PASS.

### Task 3: Dashboard section

**Files:**

- Create: `apps/web/components/project/dashboard/accuracy/{service.ts,view.tsx,section.tsx}`
- Modify: `apps/web/components/project/dashboard/root.tsx`, both locale directories' `project.json`
- Test: `accuracy/{view.test.tsx,section.test.tsx}`, `dashboard/root.test.tsx`

**Interfaces:**

- Consumes: the endpoint of Task 2; `generateWorkItemLink` from `@plane/utils`.
- Produces: `type TEstimateAccuracy`; `EstimateAccuracyService.retrieve(slug, projectId, estimateId?)` rejecting with
  the response body; `EstimateAccuracyView({workspaceSlug, projectId, data})`;
  `EstimateAccuracySection({workspaceSlug, projectId})`, SWR key `["estimateAccuracy", slug, projectId, estimateId]`.
- i18n under `project_dashboard.accuracy.`: `title, accurate, deviation, over, under, by_value, row, average,
largest, estimated_spent, steps, measured, no_data, small_sample, cost_hidden, error`; counts use ICU plurals.

- [ ] **Step 1: Write the failing tests**
  - view: figures `40%`, `+18%`, `3`, `2`; categories show no deviation tile; `measured: 0` shows `no_data` and no
    tiles; `measured: 4` shows `small_sample`, `5` does not; `visible: false` shows `cost_hidden`; a miss links to
    `/acme/browse/DSH-12/`.
  - section: hidden when either flag is not `true` or `attributes` is empty; choosing another attribute while its
    request is pending removes the previous `40%`; a plan refusal renders nothing; another error shows `error` and a
    retry button.
  - root: the section renders once the work item figures loaded, not before.
- [ ] **Step 2: Run** `npx vitest run components/project/dashboard`; expected: FAIL.
- [ ] **Step 3: Implement.** Tiles reuse `StatWidget`; each "by value" row is one stacked bar (under, accurate,
      over) with its counts in text; picker as in `home-project-report-card.tsx`; key the section by project in `root`.
- [ ] **Step 4: Run** all web tests, `tsc`, lint, format, `check:sync` (the 3 `issue.progress.*` keys are already
      missing before this work); expected: PASS otherwise.

### Task 4: Local check

- [ ] **Step 1:** `docker exec plane-api-1 python manage.py migrate billing`; expected: 0031 applied.
- [ ] **Step 2:** In the browser, open the dashboard of project `23`: the section shows "not enough data" with the
      coverage line (no completed item has spend today), at desktop and 375px width, with no horizontal scroll.
      Compare the counts with a database query. Do not change the project's work items to create data.
