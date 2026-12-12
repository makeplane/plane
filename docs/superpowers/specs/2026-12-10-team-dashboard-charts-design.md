# Team dashboard: four charts above the table

Status: approved. The product owner asked for four statistical widgets above the table that follow the
chosen date range, was offered stat cards (A) or small charts (B), and picked **B**.

## Intent

The table answers "what did each team do"; the charts answer "how is it going" at a glance.

## Approaches

- **A. Four stat cards** with a comparison to the previous period: compact, mostly repeats the table.
- **B. Four small charts** (picked): more to see at a glance, pushes the table down.

## The charts

1. **Delivered per week.** Distinct work items delivered by anyone in a team. Weeks are counted back from the
   end of the range, so the newest week is whole and the oldest may be short. A range that ends after today
   stops at today: weeks that have not happened would read as a fall.
2. **Delivered by team.** One bar per team, most first. Shared work counts for each team, so the bars do not
   add up to the total.
3. **Delivered by category.** Distinct delivered items per category value, with the share of all delivered
   items and the number that have no category.
4. **Estimated and spent time by team.** Hours, over the delivered items that have both. Two bars per team.

All four follow the date range and stay put when the table's view changes. A chart whose data the workspace
cannot fill says why, as the table does.

## API

`GET workspaces/<slug>/team-dashboard/` gains

```
"overall": {
  "delivered": 150,
  "weeks": [{"start": "2026-11-11", "end": "2026-11-12", "delivered": 3}],
  "categories": {"Bug": 40}
}
```

The server works these out because team rows cannot be added: a person can be in two teams and a work item
can have two assignees. Charts 2 and 4 use the team figures that are already sent.

## Non-goals

Comparison with the previous period, drill-down from a chart, charts per member, a cost chart.

## Constraints

Same access and flag as the dashboard (`team_dashboard`); no new flag. No chart library.
