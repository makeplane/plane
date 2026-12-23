# Sub-item Cards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** Board cards show where a work item sits in its hierarchy.
**Architecture:** A `WorkItemCardHierarchy` component reuses `useWorkItemAncestors`; a billing migration registers the flag.
**Tech Stack:** React, MobX, vitest, Django migrations.
**Spec:** docs/superpowers/specs/2026-12-23-subtask-card-hierarchy-design.md

## Global Constraints

- Flag code `subtask_card_hierarchy`, boolean, enabled on every plan, catalogue row inactive.
- Strings in both `packages/i18n/src/locales` and `packages/i18n/locales`.

## Review Focus

1. Many cards with the same unloaded parent: one request (Task 2 test).
2. Parent the user cannot open: no retry loop, card still marked (Task 2 and 3 tests).
3. A parent cycle: no hang (covered by `getWorkItemAncestors` tests).
4. Flag still loading: card as before (Task 3 test).
5. Right-to-left: the edge is on the start side (`border-s`).

---

### Task 1: Register the flag

**Files:** Create `apps/api/plane/billing/migrations/0045_register_subtask_card_hierarchy_flag.py`; modify `billing/signals.py`; test `billing/tests/test_subtask_card_hierarchy_flag.py`.

- [ ] Test: after `register_flag`, every plan has it enabled; the code is in `DEFAULT_ON_FOR_NEW_PLANS`; `has_feature` is false when the flag is active and disabled for the plan.
- [ ] Migration in the shape of 0044; add the code to `signals.py`.
- [ ] Commit.

### Task 2: Ask for a parent once

**Files:** Modify `apps/web/store/issue/issue-details/issue.store.ts` (`fetchAncestor`); test beside it.
**Produces:** `fetchAncestor(workspaceSlug, projectId, issueId): Promise<void>`, concurrent and repeat calls for one id share one request, including a failed one.

- [ ] Failing test, implement with a `Map<string, Promise<void>>` cleared on success, pass, commit.

### Task 3: The card

**Files:** Create `apps/web/components/issues/issue-layouts/kanban/card-hierarchy.tsx` (+ test), `apps/web/helpers/subtask-card-hierarchy.ts`; modify `block.tsx`, `properties/all-properties.tsx`, `work-item.json` locales.
**Produces:** `WorkItemCardHierarchy` (parent trail, level badge, start edge) and `WorkItemCardChildrenBadge`, both taking `{ issue: TIssue }`.

- [ ] Failing tests: trail shows `PRJ-14` and the parent name; `…` only from level 3; "level 3" badge; children badge only with `sub_issues_count > 0`; nothing when the flag is off or loading; unopenable parent shows the plain mark.
- [ ] Implement, wire into the card, hide the `sub_issue_count` chip in Kanban when the flag is on.
- [ ] Tests, types and lint pass; commit.
