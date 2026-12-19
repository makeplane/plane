# Project Mindmap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A per-project Mindmap whose nodes can be bound to modules (picked with `!`), show live module progress, and be joined by labelled dashed links.

**Architecture:** Three new Django models under `apps/api/plane/db`, a service module for tree rules, DRF views under `plane/app/views/mindmap`, gated by a new `project_mindmap` flag. The web side is plain React + SVG (no new dependency): pure layout and `!`-trigger functions, an SWR hook for data, a canvas that reads progress from the existing module store.

**Tech Stack:** Django/DRF/pytest (apps/api), React Router + MobX + SWR + vitest (apps/web), `@plane/i18n`, `@plane/types`.

**Spec:** `docs/superpowers/specs/2026-12-19-project-mindmap-design.md`

## Global Constraints

- New dependency: none (no React Flow). Product name in user-facing text: "Projia".
- Keep the licence header (`Copyright (c) 2023-present Plane Software, Inc. and contributors` / `SPDX-License-Identifier: AGPL-3.0-only`) on every new file, as the neighbouring files do.
- Ports: only 3xxx on the host; never 8xxx.
- Flag code `project_mindmap`, boolean, category `project`, enabled on every plan, catalogue row `is_active=False` (same shape as `0017_register_module_hierarchy_flag.py`); gate with `feature_gate_rejection`; off-plan response is HTTP 403 with `code=FEATURE_NOT_IN_PLAN_CODE`.
- Progress is never stored on a node. Percent = `completed_issues / total_issues` from `TModuleRollup`, `0` when total is `0`.
- Every user-facing string goes through `@plane/i18n` with `en` and `fa` entries.
- Roles: `ROLE.ADMIN` and `ROLE.MEMBER` write; guests read (use `ProjectEntityPermission`).
- Environment: the sandbox shell is a Linux VM over a Windows checkout. No Docker, no Postgres, no pnpm; `node_modules` holds Windows binaries. Commit with `HUSKY=0 git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit` and end each message with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Never run `git status` on the whole tree (slow): commit by explicit path. Branch: `mkh/project-mindmap`.
- Verification fallbacks, in order: run the real command; if the environment cannot, say so in the report and run the strongest check that works (backend: `uv run ruff check`, `python -m py_compile`; web: `node node_modules/typescript/bin/tsc --noEmit -p apps/web` and a `node --experimental-strip-types` run of the pure-function tests). Never claim a test passed that was not run.

## Review Focus

- A node whose module was deleted or archived: the map still loads and the node reports `module_unavailable: true` with no name.
- Moving a node under its own descendant: refused (HTTP 400), tree unchanged.
- A second root, a parent in another map, or a module from another project: refused (HTTP 400).
- A link A→B when B→A exists, a self link, or a link across maps: refused; deleting a node removes its links.
- Pasting or typing `!` in the middle of text with no match or with an empty module list: the picker shows an empty state and never swallows the typed text.

---

### Task 1: Models and migration (use haiku)

**Files:**
- Create: `apps/api/plane/db/models/mindmap.py`, `apps/api/plane/db/migrations/0151_mindmap.py`
- Modify: `apps/api/plane/db/models/__init__.py`
- Test: `apps/api/plane/tests/unit/models/test_mindmap_models.py`

**Interfaces:**
- Produces: `MindMap(ProjectBaseModel)` with `name: CharField(255)`; `MindMapNode(ProjectBaseModel)` with `mindmap` FK (`related_name="nodes"`), `parent` self FK null (`related_name="children"`), `text: TextField(blank=True)`, `position: IntegerField(default=0)`, `module` FK to `db.Module` null `SET_NULL` (`related_name="mindmap_nodes"`); `MindMapLink(ProjectBaseModel)` with `mindmap` FK (`related_name="links"`), `source` and `target` FK to `MindMapNode` (`related_name="links_out"` / `"links_in"`), `label: CharField(255, blank=True)`. Tables `mindmaps`, `mindmap_nodes`, `mindmap_links`; ordering `("position", "created_at")` for nodes. Link uniqueness: `UniqueConstraint(fields=["source","target"], condition=Q(deleted_at__isnull=True))`; a check constraint forbids `source == target`.

- [ ] **Step 1: Write failing tests** `test_node_defaults`, `test_link_rejects_self_and_duplicate_pair` (creating the same ordered pair twice raises `IntegrityError`; `source == target` raises `IntegrityError`), `test_module_delete_nulls_binding`.
- [ ] **Step 2: Run** `uv run pytest plane/tests/unit/models/test_mindmap_models.py -v` (from `apps/api`). Expected: FAIL (import error).
- [ ] **Step 3: Implement the three models** following `plane/db/models/module.py` conventions, export them in `models/__init__.py`, and generate `0151_mindmap.py` with `uv run python manage.py makemigrations db -n mindmap` (depends on `0150_workspace_default_project_manager`).
- [ ] **Step 4: Run the tests.** Expected: PASS (needs Postgres; see Global Constraints for the fallback).
- [ ] **Step 5: Commit** the five paths.

### Task 2: Feature flag (use haiku)

**Files:**
- Modify: `apps/api/plane/billing/services/entitlements.py`
- Create: `apps/api/plane/billing/migrations/0038_register_project_mindmap_flag.py`
- Test: `apps/api/plane/billing/tests/test_project_mindmap_flag.py`

**Interfaces:**
- Produces: `PROJECT_MINDMAP_FLAG_CODE = "project_mindmap"`, `PROJECT_MINDMAP_NOT_IN_PLAN_MESSAGE` (Persian, e.g. «نقشه‌ی ذهنی پروژه در پلن این ورک‌اسپیس فعال نیست.»), `project_mindmap_rejection(workspace) -> Optional[Dict[str, Any]]`.

- [ ] **Step 1: Write failing tests** modelled on `test_module_hierarchy.py`: `test_allowed_when_flag_row_missing`, `test_refused_when_active_and_plan_lacks_it`, `test_allowed_when_active_and_plan_has_it`.
- [ ] **Step 2: Run** `uv run pytest plane/billing/tests/test_project_mindmap_flag.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the constants and `project_mindmap_rejection` next to `module_hierarchy_rejection`; migration `0038` copies `0017` (dependency `("billing", "0037_register_project_manager_role_flag")`, name «نقشه‌ی ذهنی پروژه (Mindmap)»).
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 3: Tree rules service (use sonnet)

**Files:**
- Create: `apps/api/plane/utils/mindmap.py`
- Test: `apps/api/plane/tests/unit/utils/test_mindmap_rules.py`

**Interfaces:**
- Consumes: Task 1 models; `plane.utils.module_rollup` is not used.
- Produces (all raise `MindMapRuleError(message: str)`, a `ValueError` subclass, on a refused input):
  - `serialize_mindmap(mindmap) -> dict` returning `{"id","name","nodes":[{"id","parent_id","text","position","module_id","module_unavailable"}],"links":[{"id","source_id","target_id","label"}]}`; `module_id` is `None` and `module_unavailable` is `True` when the node's module is deleted or archived (`archived_at` set).
  - `create_node(mindmap, *, parent_id, text, module_id) -> MindMapNode`: with no root yet `parent_id` must be `None`; otherwise `parent_id` is required and must belong to the same map; `module_id` must be a live, non-archived module of the same project; `position` = next free sibling index.
  - `update_node(node, *, text=None, parent_id=..., position=None, module_id=...) -> MindMapNode`: moving under itself or a descendant is refused; the root cannot get a parent; passing `module_id=None` unbinds.
  - `delete_node(node) -> None`: soft-deletes the node, all descendants and every link touching any of them; deleting the root leaves an empty map.
  - `create_link(mindmap, *, source_id, target_id, label) -> MindMapLink`: refuses self links, nodes of another map, and a pair that already has a link in either direction.
  - `fill_from_modules(mindmap) -> int` (count added): per the spec, skips modules already bound in this map, archived or deleted modules; creates an unbound root if none; attaches top-level modules (no live parent) under the root and keeps `Module.parent` shape; idempotent.

- [ ] **Step 1: Write failing tests**, one per behaviour above, including: `test_cycle_move_refused`, `test_second_root_refused`, `test_foreign_project_module_refused`, `test_delete_node_removes_subtree_and_links`, `test_unavailable_module_hides_name_and_id`, `test_reverse_link_refused`, `test_fill_twice_adds_nothing_second_time`, `test_fill_skips_archived_module`.
- [ ] **Step 2: Run** `uv run pytest plane/tests/unit/utils/test_mindmap_rules.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the functions in `plane/utils/mindmap.py`; descendant lookup is a loop over `children` with a visited set (maps are small).
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 4: Serializers, views, URLs (use sonnet)

**Files:**
- Create: `apps/api/plane/app/views/mindmap/__init__.py`, `apps/api/plane/app/views/mindmap/base.py`, `apps/api/plane/app/urls/mindmap.py`
- Modify: `apps/api/plane/app/views/__init__.py`, `apps/api/plane/app/urls/__init__.py`
- Test: `apps/api/plane/tests/contract/app/test_mindmap_app.py`

**Interfaces:**
- Consumes: Task 2 `project_mindmap_rejection`; Task 3 service functions.
- Produces endpoints under `workspaces/<slug>/projects/<project_id>/` with `ProjectEntityPermission`, each first calling `project_mindmap_rejection(project.workspace)` and returning 403 when it is not `None`; a `MindMapRuleError` becomes HTTP 400 `{"error": str(e)}`:
  - `mindmaps/` GET list (`[{"id","name"}]`), POST `{name}` → 201 with `serialize_mindmap`.
  - `mindmaps/<uuid:mindmap_id>/` GET → `serialize_mindmap`; PATCH `{name}`; DELETE → 204.
  - `mindmaps/<uuid:mindmap_id>/nodes/` POST `{parent_id, text, module_id}` → 201 node dict.
  - `mindmaps/<uuid:mindmap_id>/nodes/<uuid:node_id>/` PATCH (fields of `update_node`), DELETE → 204.
  - `mindmaps/<uuid:mindmap_id>/links/` POST `{source_id, target_id, label}` → 201; `.../links/<uuid:link_id>/` PATCH `{label}`, DELETE → 204.
  - `mindmaps/<uuid:mindmap_id>/fill-from-modules/` POST → 200 `{"added": int, "mindmap": serialize_mindmap}`.
  - A mindmap, node or link outside the URL's project or workspace is HTTP 404.
- URL names prefixed `project-mindmap-`.

- [ ] **Step 1: Write failing contract tests** (fixtures as in `test_module_hierarchy_app.py`): `test_create_and_retrieve_map`, `test_node_crud_and_subtree_delete`, `test_bind_module_and_unavailable_flag`, `test_link_label_edit_and_delete`, `test_fill_endpoint_idempotent`, `test_flag_off_plan_is_403`, `test_guest_can_read_not_write`, `test_other_project_map_is_404`.
- [ ] **Step 2: Run** `uv run pytest plane/tests/contract/app/test_mindmap_app.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the views on `BaseAPIView` (APIView-style, one class per URL group), register them in `views/__init__.py`, and include `mindmap_urls` in `urls/__init__.py`.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 5: Types and service (use haiku)

**Files:**
- Create: `packages/types/src/mindmap.ts`, `apps/web/services/mindmap.service.ts`
- Modify: `packages/types/src/index.ts`

**Interfaces:**
- Produces types: `TMindmapNode = { id: string; parent_id: string | null; text: string; position: number; module_id: string | null; module_unavailable: boolean }`, `TMindmapLink = { id: string; source_id: string; target_id: string; label: string }`, `TMindmap = { id: string; name: string; nodes: TMindmapNode[]; links: TMindmapLink[] }`, `TMindmapListItem = { id: string; name: string }`.
- Produces `class MindmapService extends APIService` (same constructor as `ModuleService`) with methods, each returning the response body and rethrowing `error?.response?.data`: `list(workspaceSlug, projectId): Promise<TMindmapListItem[]>`, `create(workspaceSlug, projectId, name): Promise<TMindmap>`, `retrieve(workspaceSlug, projectId, mindmapId): Promise<TMindmap>`, `rename(…, mindmapId, name)`, `remove(…, mindmapId)`, `createNode(…, mindmapId, data: { parent_id: string | null; text: string; module_id: string | null }): Promise<TMindmapNode>`, `updateNode(…, mindmapId, nodeId, data: Partial<Pick<TMindmapNode, "text" | "parent_id" | "position" | "module_id">>): Promise<TMindmapNode>`, `deleteNode(…, mindmapId, nodeId)`, `createLink(…, mindmapId, data: { source_id: string; target_id: string; label: string }): Promise<TMindmapLink>`, `updateLink(…, mindmapId, linkId, label)`, `deleteLink(…, mindmapId, linkId)`, `fillFromModules(…, mindmapId): Promise<{ added: number; mindmap: TMindmap }>`.

- [ ] **Step 1: Write the types and service** to match the API of Task 4 exactly.
- [ ] **Step 2: Run** `node node_modules/typescript/bin/tsc --noEmit -p packages/types` (fallback allowed). Expected: no errors.
- [ ] **Step 3: Commit.**

### Task 6: Pure layout and `!` trigger (use sonnet)

**Files:**
- Create: `apps/web/components/mindmap/layout.ts`, `apps/web/components/mindmap/module-trigger.ts`
- Test: `apps/web/components/mindmap/layout.test.ts`, `apps/web/components/mindmap/module-trigger.test.ts` (vitest, like `store/module_filter.store.test.ts`)

**Interfaces:**
- Produces in `layout.ts`:
  - `NODE_WIDTH = 220`, `NODE_HEIGHT = 72`, `H_GAP = 60`, `V_GAP = 16`.
  - `layoutTree(nodes: TMindmapNode[], direction: "ltr" | "rtl"): Record<string, { x: number; y: number }>`: root at `x = 0`; children one column over (right for `ltr`, left for `rtl`), siblings ordered by `position`; each parent vertically centred on its children; leaves stacked `NODE_HEIGHT + V_GAP` apart; nodes whose parent is missing are laid out as extra roots below. Deterministic.
  - `linkPath(from: {x:number;y:number}, to: {x:number;y:number}): string`: an SVG cubic path between the node centres' nearest horizontal edges.
- Produces in `module-trigger.ts`:
  - `findModuleTrigger(text: string, caret: number): { start: number; query: string } | null`: the nearest `!` before the caret that is at the start of the text or after whitespace, with no whitespace between it and the caret; `query` is the text after it.
  - `applyModulePick(text: string, trigger: { start: number }, caret: number): string`: removes `text[start..caret]` and tidies one doubled space.
  - `filterModules<T extends { name: string }>(modules: T[], query: string): T[]`: case-insensitive substring match, Persian-safe (normalise `ي`→`ی`, `ك`→`ک`); empty query returns all.

- [ ] **Step 1: Write failing tests**: `layoutTree` (single root; two children ordered by `position`; parent centred; `rtl` mirrors x; orphan becomes a root), `findModuleTrigger` (`"a !au"`→`{start:2,query:"au"}`, `"a!b"`→`null`, `"!"`→`{start:0,query:""}`, caret before the `!`→`null`), `applyModulePick`, `filterModules` (normalised Arabic yeh matches Persian yeh; no match → `[]`).
- [ ] **Step 2: Run** `pnpm turbo run test --filter=web` or `node --experimental-strip-types` on the same assertions if vitest cannot run. Expected: FAIL first.
- [ ] **Step 3: Implement** both files.
- [ ] **Step 4: Run again.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 7: Data hook (use haiku)

**Files:**
- Create: `apps/web/components/mindmap/use-mindmap.ts`

**Interfaces:**
- Consumes: Task 5 `MindmapService`, types.
- Produces: `useMindmap(workspaceSlug: string, projectId: string, mindmapId: string)` returning `{ mindmap: TMindmap | undefined; isLoading: boolean; error: unknown; addNode(parentId: string | null, text?: string): Promise<TMindmapNode>; editNode(nodeId: string, data: Parameters<MindmapService["updateNode"]>[3]): Promise<void>; removeNode(nodeId: string): Promise<void>; addLink(sourceId: string, targetId: string, label?: string): Promise<void>; editLink(linkId: string, label: string): Promise<void>; removeLink(linkId: string): Promise<void>; fillFromModules(): Promise<number>; }`. SWR key `["mindmap", workspaceSlug, projectId, mindmapId]`; every action calls the service, then `mutate()` (no optimistic updates); errors surface through `setToast` (`TOAST_TYPE.ERROR`) with the API's `error` text.

- [ ] **Step 1: Implement** the hook.
- [ ] **Step 2: Type check** (fallback allowed). Expected: no errors.
- [ ] **Step 3: Commit.**

### Task 8: Canvas and node components (use sonnet)

**Files:**
- Create: `apps/web/components/mindmap/canvas.tsx`, `node-card.tsx`, `link-edge.tsx`, `module-picker.tsx`, `index.ts`

**Interfaces:**
- Consumes: Tasks 6 and 7; `useModule()` (`store.module`: `getProjectModuleDetails`, `getModuleById`, `progressMap`, `fetchModules`, `fetchHierarchyProgress`); `useAppTheme`/direction from the i18n language (`fa` is rtl).
- Produces: `MindmapCanvas({ workspaceSlug, projectId, mindmapId }: {…strings})` (observer) rendering an SVG layer (tree edges solid, links dashed with the label as `<text>` on a background rect at the curve midpoint) under absolutely positioned `NodeCard`s, inside a pan/zoom wrapper (background drag pans, ctrl/wheel zooms, buttons for zoom in/out/reset). Behaviour:
  - `NodeCard`: inline editable text; unbound shows text only; bound shows the live module name, status and a progress bar with `Math.round(100 * completed_issues / total_issues)` (0 when total is 0) from `progressMap[module_id]`, and links to `/${workspaceSlug}/projects/${projectId}/modules/${module_id}`; `module_unavailable` shows the i18n label `mindmap.module_unavailable` and no name; menu: add child, add sibling, unbind, delete.
  - Typing `!` runs `findModuleTrigger` on each change and opens `ModulePicker` (modules from `getProjectModuleDetails(projectId)`, filtered with `filterModules`, empty list shows `mindmap.no_modules`); Enter or click calls `applyModulePick` then `editNode(id, { text, module_id })`; Escape closes the picker leaving the text.
  - A connector handle on each node: dragging to another node calls `addLink`; clicking a dashed link opens an inline input for its label (`editLink` on Enter/blur) with a delete button (`removeLink`).
  - Toolbar button "fill from modules" calls `fillFromModules` and toasts the count.
  - On mount: `fetchModules(workspaceSlug, projectId)` and `fetchHierarchyProgress(workspaceSlug, projectId)`.

- [ ] **Step 1: Implement** the components in small files, one responsibility each.
- [ ] **Step 2: Type check** (fallback allowed). Expected: no errors.
- [ ] **Step 3: Commit.**

### Task 9: Pages, routes, navigation, i18n (use haiku, sonnet if the i18n loader needs changes)

**Files:**
- Create: `apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/mindmaps/(list)/{layout,page}.tsx`, `.../mindmaps/(detail)/{layout.tsx,[mindmapId]/page.tsx}`, `packages/i18n/src/locales/en/mindmap.json`, `packages/i18n/src/locales/fa/mindmap.json`
- Modify: `apps/web/app/routes/core.ts`, `apps/web/components/navigation/use-navigation-items.ts`, the i18n loader/index that lists the locale JSON files, and `navigation.json` (`sidebar.mindmaps`) in `en` and `fa`.

**Interfaces:**
- Consumes: Task 5 service, Task 8 `MindmapCanvas`.
- Produces: routes `:workspaceSlug/projects/:projectId/mindmaps` (list with "new map" button creating a map named from `mindmap.default_name`, rename and delete) and `:workspaceSlug/projects/:projectId/mindmaps/:mindmapId` (title + `MindmapCanvas`); a navigation item `{ key: "mindmaps", i18n_key: "sidebar.mindmaps", sortOrder: 3.5 (or the next free slot), access: [ADMIN, MEMBER], shouldRender: !!project?.module_view }`. The list page shows `mindmap.not_in_plan` when the API returns 403.
- i18n keys (both locales): `mindmap.title`, `.default_name`, `.new`, `.rename`, `.delete`, `.add_child`, `.add_sibling`, `.unbind`, `.fill_from_modules`, `.filled` (`{count}`), `.no_modules`, `.module_unavailable`, `.link_label_placeholder`, `.not_in_plan`, `.empty`, `sidebar.mindmaps`.

- [ ] **Step 1: Implement** pages by copying the structure of the modules list and detail pages.
- [ ] **Step 2: Type check and JSON check** (`node -e "JSON.parse(...)"` on both files). Expected: no errors; same keys in `en` and `fa`.
- [ ] **Step 3: Commit.**

### Task 10: Final check and changelist (use sonnet)

**Files:**
- Create: `docs/superpowers/plans/2026-12-19-project-mindmap-changelist.md`

- [ ] **Step 1: Run** every verification available (Global Constraints), list those that could not run, and re-read the spec once against the code.
- [ ] **Step 2: Write the changelist** with the added/changed files and a short Persian rationale for the product owner (required by `AGENTS.md`).
- [ ] **Step 3: Commit.**
