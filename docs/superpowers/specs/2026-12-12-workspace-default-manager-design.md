# "Manager" in the workspace invite: a default for projects

Follows `2026-12-12-project-manager-role-design.md`.

## Why

The PO looks for the Manager role where people are invited, which is the workspace dialog. The role itself
belongs to a project.

## Approaches

1. **A default for projects (chosen).** The workspace lists offer Manager. The person is a workspace Member
   with a "manager by default" mark; it sets the role they start with when added to a project.
2. A full workspace role. Manager in every project they belong to, and every workspace permission check would
   have to learn the new role. Much larger, not asked for.
3. A hint only, pointing to the project's members page. Changes nothing the PO can use.

## Rules

- Offered in the workspace invite dialog, the pending invitations and the workspace members table.
- Only a workspace admin can set it, and only for a workspace Member. Choosing any other role clears it.
- Stored as `default_project_manager` on the workspace member and invitation. Workspace permissions do not change.
- Used when the person is added to a project (add member, add team) and when they join a public project.
  The project's admin can still choose another role.
- Existing project memberships are not changed.
- Behind `project_manager_role`, like the role: with it off the choice is hidden, refused and ignored.

Not covered: the invite step of onboarding, and project invitations by email, where the inviter picks the role.
