# Sub-work items on board cards (approved 2026-12-23)

## Intent

On the board a sub-work item looks like any other card. People need to tell, at a glance, a top item,
a middle item and a leaf apart, and see what a sub-item belongs to.

## Design

Kanban cards only, behind the flag `subtask_card_hierarchy` (boolean, on in every plan).

- Sub-item: a line above the card with the direct parent's identifier and name, led by `…` when
  there are higher parents.
- Sub-item: a coloured start edge and a "Level N" badge (top item is level 1). Level 4 and deeper
  share a colour. The badge carries the meaning; colour only repeats it.
- Item with children: always a "N sub-items" badge, whatever the "sub-work item count" display
  property says; it replaces that chip on the card.
- A parent that is not loaded is fetched once; one that cannot be opened leaves the card with a
  plain "Sub-item" mark and no level.
- Flag off: the card is as before.

## Approaches

- A (chosen): trail and level badge on each card. Columns, ordering and drag and drop are unchanged.
- B: nest children under the parent. Clearer, but only works within one column and interferes with
  ordering, drag and drop and pagination.

## Non-goals

List, spreadsheet, calendar and Gantt layouts; done/total progress of children; API changes.
