---
name: create-pull-request
description: Use when creating a pull request for the current branch — gathers branch context, generates a PR description following the repo's pull_request_template.md, and creates the PR with a Plane work item ID prefix in the title.
user_invocable: true
---

# Create PR

Create a pull request using the repo's PR template, a Plane work item ID as the title prefix, and a fully filled-out description based on the actual diff.

## Workflow

1. **Determine the base branch**: Default to `preview` unless the user specifies otherwise.

2. **Gather context** (in parallel):
   - `git status -s` — check for uncommitted changes
   - `git diff <base>...HEAD --stat` — files changed
   - `git log <base>...HEAD --oneline` — all commits on the branch
   - `git diff <base>...HEAD --no-color` — full diff for understanding changes (if very large, focus on the most important files first)
   - `git rev-parse --abbrev-ref --symbolic-full-name @{u}` — check if branch tracks a remote
   - Read `.github/pull_request_template.md` from the repo root

3. **Determine work item ID**:
   - Extract from branch name if it contains an identifier (e.g., `chore/silo-1146-foo` → `SILO-1146`, `feat/web-1234-x` → `WEB-1234`)
   - If not found in branch name, ask the user

4. **Draft the PR** using the template from step 2:

   **Title**: `[WORK-ITEM-ID] <type>: <concise summary>` (under 70 chars)
   - Type reflects the change: `fix`, `feat`, `chore`, `refactor`, `docs`, `perf`, etc.

   **Body**: Fill in every heading from the PR template, in the template's order, from the actual diff. Never delete a heading; write "None" (or "N/A" for Media) where nothing applies. One line per bullet, no paragraphs; whole body under ~40 lines, under ~12 for a small fix. Strip the template's HTML comments from the final body.
   - **What** — `**Was:**` / `**Now:**` in the user's terms, then the approach in at most 4 bullets. Not a file list, not a commit log.
   - **Where to look** — Highest priority: write it first and never leave it "None". A numbered reading order in dependency order (schema → API → wiring → UI), at most 8 lines, each `N. <tier> \`path\` — why`. Tiers: 🔴 read fully (auth, permissions, workspace scoping, migrations, public API shapes, user input), 🟡 skim, ⚪ mechanical and grouped by directory with a file count. End with **Watch out for:** the one or two decisions most likely to draw pushback.
   - **Blast Radius** — The flows that run changed code and must be retested, including ones outside the diff. Find them by searching the repo for consumers of what changed, not from the file list. One line each: flow (surface) — what to check.
   - **Proof** — Opens with the Confidence callout (see **Confidence** below), then **Ran** (link runs, do not recite pass counts), **Tests (React and TypeScript changes only)** (tests added or changed and the edge cases they cover; "N/A" for any other pull request), **Try it** (steps written for the reviewer), **Not verified**. Never claim manual testing that did not happen.
   - **Rollout** — One bullet per item that applies: migration (reversible? backfill?), env or flag, deploy order, breaking contract, rollback. Else "None".
   - **Media** — Before and after for UI changes (leave `<!-- Add screenshots here -->` if you cannot capture them), else "N/A".
   - **Links** — The work item ID, design or plan doc, stack or follow-ups, any linked issues or Sentry IDs mentioned in the conversation, and **DRI / session**.

   Append a Claude Code session line at the bottom of the body.

5. **Push and create** (in parallel where possible):
   - Push branch with `-u` if no upstream is set
   - Create PR via `gh pr create` using a HEREDOC for the body

6. **Return the PR URL** to the user.

## Example Title

```
[SILO-1146] fix: allow relative URLs for configuration_url and improve app tile visibility
```

## Confidence

The callout at the top of Proof tells a reviewer how hard to look, so score it from the testing, never from how the code feels. Keep the template's alert syntax, with exactly one level:

```markdown
> [!IMPORTANT]
> **Confidence: Medium** — API contract tests green; drag-and-drop in calendar layout not exercised
```

| Level  | Requires                                                                       |
| ------ | ------------------------------------------------------------------------------ |
| High   | every Blast Radius flow verified (run linked or steps performed), no open risk |
| Medium | core flows verified; every gap listed under Not verified                       |
| Low    | key flows unverified — say "test before merge"                                 |

Score after writing Ran and Not verified. A non-empty Not verified caps the score at Medium. Code reading and "should work" are not verification.

## Guidelines

- Keep the description concise but informative
- Use bullet points when listing multiple changes
- Focus on user-facing impact, not implementation details
- Don't fabricate testing: Ran and Try it list only what was run or can be run against the actual changes

## Common Mistakes

- Summarizing only the latest commit instead of all commits on the branch
- Forgetting to check for an upstream before pushing
- Using a work item ID format that doesn't match the branch convention
- Wrapping the PR body in a code fence when passing it to `gh pr create`
