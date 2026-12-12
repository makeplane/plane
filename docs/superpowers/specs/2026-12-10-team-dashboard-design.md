# Team dashboard

Status: approved. Items marked **(my call)** were not discussed.

## Intent

Managers want to see, over a calendar period they choose, how each team and each of its members performed: work
items, points, time, cost and categories. It lives in the Teams hub.

## Goals

- Compare the workspace's teams side by side and open a team to see its members.
- Pick any date range; presets of 30 and 90 days.
- Five views of the same teams: Tasks, Points, Time, Cost, Categories.

## Not goals

- No score, ranking or grade for people or teams.
- No export, no charts over time, no cross-workspace comparison.
- No new link between a team and a project.

## Anti-goals

- A team total that counts one work item twice because two of its members share it.
- A money or point total that mixes currencies, or compares an estimate of one set of items with the spend of
  another.
- Showing actual cost to someone who may not read hourly rates.

## Constraints

- A team has only members. Its performance is the work of its members in all non-archived projects of the workspace.
- Access: workspace admins only, in the API and in the page.
- New feature flag `team_dashboard`, boolean, enabled in every plan. The existing `teams` flag must also allow.
- The range picker follows the user's calendar (Gregorian or Persian).
- Queries must not grow with the number of members or work items; per-project queries are acceptable.
- Text in all locales, in both locale folders. Right-to-left and narrow screens as the company dashboard.

## Approaches

1. **One page, teams table that opens to members** (chosen). Compares teams and drills down in one place.
2. One team at a time, picked from a list. More room per team, no comparison.

## Page

Teams hub, first submenu "Dashboard", and the page the Teams rail opens for those who may see it **(my call)**.
Top: date range and presets (default: the last 30 days), then the five views as tabs. One table: a row per team,
which opens to a row per member. Teams and members are ordered by name; columns can be sorted.

## What is counted

A member counts while they are an active, non-bot member of the workspace. A member of two teams counts in both.
Days are calendar days of each project's timezone; the range includes both ends, at most 366 days **(my call)**.

**Delivered:** work items completed inside the range, archived or not, assigned to the member. A shared item counts
in full for each assignee and once in the team's row.

| View       | Columns                                                                                                            |
| ---------- | ------------------------------------------------------------------------------------------------------------------ |
| Tasks      | Members, delivered, on time (share of delivered that had a due date), overdue at the end of the range, logged time |
| Points     | Estimated, spent, difference, measured (n of delivered)                                                            |
| Time       | The same, in hours                                                                                                 |
| Cost       | The same, one line per currency                                                                                    |
| Categories | Delivered items per category value                                                                                 |

- **Overdue at the end of the range:** due before the last day of the range and not completed by then; cancelled
  work is left out. Reopened work is not traced.
- **Logged time:** the member's own time logs that started inside the range, whatever the item.
- **Points, time, cost:** each project's attribute of that type, primary or not. Estimated and spent are summed over
  the delivered items that have both; "measured" says how many those are. Parents whose figures are rolled up from
  sub-work items are left out. Time estimates in days, weeks or months are converted to hours the way logged time
  is. Cost spend comes from hourly rates and only fully priced items count.
- **Categories:** each project's categories attribute; values with the same name are added together **(my call)**.
- A view whose attribute no project uses, or that the plan or the viewer's rights leave out, says so.
- A workspace without teams shows a short note with a link to the Teams page.

## Demo data

The demo seeder gains a few teams, a cost and a categories attribute and hourly rates, so every view has figures,
and can add these to demo projects that already exist.

## Testing

- API: access and both flags; the range edges; each view's figures; the shared item; a member in two teams; a
  removed member; rolled-up parents; two currencies; cost hidden without rate access.
- Web: each view's filled and empty state, opening a team, the range presets.
- Browser: demo data at desktop, 375px and RTL.

## Left to the builder

Component split, response shape, whether one request serves all five views.
