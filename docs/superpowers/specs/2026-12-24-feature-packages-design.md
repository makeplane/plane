# Feature packages in the plan settings

## Why

The plan settings listed 51 feature flags, one row each. The product owner asked for fewer, easier choices.

## Approaches

1. **Group the rows under headings.** Nothing to migrate, but still 51 rows.
2. **Packages: one switch for a set of related flags (chosen).** The server and the stored grants stay as they are, and a package can be split again later.
3. **Merge the flags themselves.** Fewer flags everywhere, at the cost of a data migration and changes to every gate.

## Design

- 15 packages in 5 sections, defined in `apps/admin/lib/feature-packages.ts`.
- A package switch is on only when every flag in it is on. Partly on shows the count and what is off; clicking turns all on.
- The numeric flag `projects` keeps its own row, with a switch and a limit field.
- `design_system`, `design_system_template`, `home_tabs`, `public_pricing` and `multi_month_billing` are not shown in the plan settings.
- A flag that no package names is listed on its own under "Other", so a new flag is never hidden.
- The default feature flags page is unchanged and still lists every flag.

## Known consequences

- The panel can no longer sell the parts of a package separately.
- A plan that holds its own grant of a system flag (new plans get one for several of them) keeps that answer: the default flags page does not override it, and the panel no longer shows it. For `multi_month_billing` this means multi-month buying can only be turned off for such a plan through the API.
