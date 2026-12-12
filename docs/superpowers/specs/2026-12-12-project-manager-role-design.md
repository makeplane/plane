# Project Manager role

**Why (PO):** deleting and cancelling work, and estimating it, are decisions of whoever runs the project, not of every
member.

## Approaches considered

1. **A fourth project role (chosen).** `ProjectMember.role = 18`, between Member (15) and Admin (20). One central
   rule keeps the existing checks: wherever Member is allowed, Manager is allowed.
2. A "manager" flag on a Member. Fewer changes, but data and API would still say Member.

## Rules

Project roles only; workspace roles are unchanged. A workspace guest cannot be a project manager. A workspace admin
who is a member of the project counts as its admin, as before.

A Manager can do everything a Member can, plus, together with Admin:

| Action                                                               | Admin | Manager | Member | Guest |
| -------------------------------------------------------------------- | ----- | ------- | ------ | ----- |
| Delete work items, modules, cycles (single and bulk), including own  | yes   | yes     | no     | no    |
| Move a work item or module into or out of Cancelled                  | yes   | yes     | no     | no    |
| Set or change the estimate of a work item                            | yes   | yes     | no     | no    |
| Rename a work item, accept or decline intake, edit others' time logs | yes   | yes     | no     | no    |

Admin only: define estimate systems, project settings, members, states, labels, archive, publish or delete the project,
see cost and hourly rates.

Logging time and spend is unchanged (Member and above). Archiving work items, modules and cycles stays with Member.
Automations are not restricted.

## Feature flag

`project_manager_role`, granted to every plan (catalogue row inactive by convention, so it applies until an operator
restricts it). Refused by the plan: the role cannot be assigned, an existing manager acts as a member, and the rules
above give way to the previous behaviour.

## Where it is enforced

The app API and the external API (`/api/v1`) enforce the same rules; the web app only hides what the server refuses.
A refusal is HTTP 403 with error code `PROJECT_MANAGER_REQUIRED` (4108).
