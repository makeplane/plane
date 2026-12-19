# Project Mindmap

Requested by the product owner on 2026-12-19. Approach chosen: independent mindmap with its own node tree, plus a
one-time "fill from the module hierarchy" action (approach C of: independent / view of the module tree / independent
plus fill).

## Why

Planning and ideation (a map) live apart from execution (modules). The product owner wants a map where any node can be
bound to a module, so the map shows the live state of the project: each bound node shows that module's progress.

## Goals

- A project has one or more mindmaps. A mindmap is a tree of nodes (one root, any depth).
- A node is **free** (text only) or **bound** to exactly one module of the same project.
- A bound node shows the module's name, status and progress, live. Clicking it opens the module page.
- Typing `!` in a node's text opens a module picker; picking binds the node.
- Any two nodes can be joined by a **dashed link** that carries a text label. Links are cross-references, separate
  from the parent/child tree.
- "Fill from the module hierarchy" copies the module tree (`Module.parent`) into the map as bound nodes, once.

## Non-goals

- No work items, cycles, pages or views as nodes (modules only).
- No workspace-level or cross-project maps.
- No live sync back: moving a node never changes `Module.parent`, and filling copies once and stays independent.
- No real-time multi-user editing (last write wins).
- No free dragging of nodes: layout is automatic (tree), the user reorders siblings only.

## Anti-goals

- Progress must never be stored on a node (it would go stale). A map that disagrees with the modules is a failure.
- A node bound to a module the viewer cannot see must not leak that module's name.

## Data model (apps/api, db app)

- `MindMap(ProjectBaseModel)`: `name`.
- `MindMapNode(ProjectBaseModel)`: `mindmap` FK, `parent` self FK (null for the root, `SET_NULL`-free: deleting a node
  deletes its subtree in the service), `text`, `position` int (order among siblings), `module` FK to `Module`
  (null; `DO_NOTHING` without a DB constraint, so the deletion task never clears the binding and a deleted module reads as unavailable).
- `MindMapLink(ProjectBaseModel)`: `mindmap` FK, `source` and `target` FK to `MindMapNode`, `label` (blank allowed).
  Unique per (source, target) among live rows; no self links; source and target must be in the same map.

Soft delete follows `ProjectBaseModel`. A module that is deleted or archived leaves the node in place; the API reports
`module: null` plus `module_unavailable: true`.

## API (app urls, under `workspaces/<slug>/projects/<project_id>/`)

- `mindmaps/` list/create, `mindmaps/<id>/` retrieve/update/delete. Retrieve returns nodes and links together.
- `mindmaps/<id>/nodes/` create; `.../nodes/<node_id>/` update (text, parent, position, module), delete (subtree).
- `mindmaps/<id>/links/` create; `.../links/<link_id>/` update label, delete.
- `mindmaps/<id>/fill-from-modules/` creates bound nodes mirroring `Module.parent`; refuses a non-empty map's duplicates
  (a module already bound in this map is skipped).
- Progress is not served here. The web reads it from the existing `modules/hierarchy-progress/`.
- Permission: `ROLE.ADMIN`, `ROLE.MEMBER` write; guests read. A node may only bind a module of the same project.
- Gate: feature flag `project_mindmap` (boolean, category `project`, enabled on every plan, catalogue row registered by
  a billing migration), read with `has_feature` through a `project_mindmap_rejection` helper (HTTP 403 off-plan).

## Web (apps/web)

- Route `:workspaceSlug/projects/:projectId/mindmaps` (list) and `.../mindmaps/:mindmapId` (canvas), and a nav entry
  next to Modules.
- Canvas is plain React + SVG, no new dependency: a pure layout function (tree, RTL aware) gives each node a position;
  pan by dragging the background, zoom with the wheel and buttons.
- Node: inline-editable text. Typing `!` opens the picker (filtered by what follows `!`); Enter or click removes the
  `!query` fragment, binds the node, and keeps any other text as a subtitle. Menu: add child, add sibling, unbind,
  delete.
- Link: each node has a connector handle; dragging it onto another node creates a dashed link. A link is drawn as a
  dashed curve; clicking it edits its label inline (text sits on the line) and offers delete.
- Progress: MobX module store `fetchHierarchyProgress` plus `getModuleById` feed the bound node (percent = completed
  over total, from the roll-up).
- All text through `@plane/i18n` (`fa` and `en`), user-facing name "Projia".

## Approaches considered

- Independent map with its own tree (chosen, with the fill action): free nodes, no coupling to `Module.parent`.
  Trade-off: the map and the module tree may differ, which is fine for a planning tool.
- A view of the module hierarchy: simplest but no free nodes, so it cannot meet "any point can be bound".
- React Flow instead of custom SVG: nicer interaction out of the box, but adds a dependency; the layout is a plain tree,
  so it was not worth it.

## Decisions left to the builder (my calls)

- Auto-layout spacing, colours and link curve shape follow the existing design tokens.
- One map per click "new map" with a default name; a project may have many.
- Optimistic UI is not used; each edit saves then refreshes the map.

## Answers from the builder check (my calls unless noted)

- **Progress**: read straight from `project_rollups` (`modules/hierarchy-progress/`), which already rolls sub-modules
  and sub-work items into a parent. Percent = `completed_issues / total_issues`, and 0 when the total is 0. The map adds no
  rule of its own.
- **Who sees a module**: visibility is project membership, same as the modules list. Anyone who can open the map is in
  the project, so a bound node may carry the module's name and status. A module deleted or archived is reported as
  unavailable and its name is not sent.
- **Fill from modules**: a module already bound in this map is skipped, so running it twice adds nothing the second time.
  New nodes attach under the map's root (the root is created, unbound, when the map has none) and keep the module tree's
  shape among themselves. It never rejects the whole request.
- **Links**: stored with a source and a target but drawn without arrowheads and treated as undirected: a link is refused
  when the same pair already has one in either direction. Deleting a node deletes its links in the same service call.
- **Archived modules**: the `!` picker and the fill action skip archived and deleted modules.
- **Feature gate**: the catalogue row is registered by a new billing migration `0038_register_project_mindmap_flag.py`
  (same shape as 0017: every plan enabled, row starts inactive). The 403 only applies when an operator activates the flag
  and a plan lacks it; until then nothing is gated.
