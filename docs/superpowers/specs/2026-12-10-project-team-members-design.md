# Choosing which team members are in a project

Status: approved (option 1).

## Intent

From a project's members page an admin adds a whole team and takes out whichever of its members they want.

## Approaches

1. **The team dialog manages the team in the project** (chosen): a tick per member; ticked newcomers are added,
   unticked members are removed; the button says what it will do.
2. A card per team on the members page. More visible, but a team is not linked to a project, so it would need a
   new table or show every team with a member in the project.

## Rules

- Everyone starts ticked. New members get their workspace role, up to the admin's own project role.
- Yourself and anyone with a higher role are locked, as the server refuses to remove them.
- If any change is refused the dialog stays open and says why; the others stay done.
- Adding a team is a one-time action: later changes to the team do not reach the project.
- Under the existing `teams` flag; no new flag. The dialog's text is English, as the rest of the Teams screens.
