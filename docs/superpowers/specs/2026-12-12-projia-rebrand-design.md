# Rebrand to Projia

Status: waiting for approval.

## Intent

The product is offered under the owner's own name, **Projia**. It stays on the Plane code base under
AGPL-3.0: users of Projia see Projia everywhere, and can reach the source of the version they use.

## Approaches

- **A. A script that rewrites the texts (recommended).** What a file says is what the user sees. The diff is
  large, but after taking upstream changes the script is run again. A test fails if the old name comes back.
- **B. Replace the word while the app loads its texts.** Very few changed files, but hard-coded strings and
  emails are not covered, and a word that only looks like the name (German "Plane" = "plan!") is replaced too.
- **C. Edit by hand.** No tool to keep, and the work is repeated after every upstream update.

## In scope

| Part            | Change                                                                                   |
| --------------- | ---------------------------------------------------------------------------------------- |
| Texts           | "Plane" becomes "Projia" in both locale folders, all languages; "Plane AI" → "Projia AI" |
| Hard-coded text | page titles, descriptions, manifests of web, admin and space                             |
| Emails          | subjects, bodies and sender name                                                         |
| Logo            | `PlaneLogo` and `PlaneLockup` draw a plain "Projia" wordmark; simple placeholder icons   |
| Links to Plane  | docs, forum, support and marketing links are removed until Projia has its own            |
| Telemetry       | the scheduled push of instance counts to `telemetry.plane.so` is removed                 |
| Source code     | a "Source code" link to the public repository in the help menu, sign-in and public pages |
| Translate skill | the do-not-translate list says Projia                                                    |

## Stays as it is

`LICENSE.txt` and the copyright headers; internal names that no user sees (`@plane/*` packages, environment
variables, database names, `X-Plane-*` webhook headers); plan names.

## Flag

None. A name is not a capability to sell per plan, and the source link is owed under the license.

## Testing

A test that no user-facing text holds the old name; component tests for the wordmark and the source link;
a look in the browser at sign-in, home, the help menu and one email template.

## Non-goals

A designed logo, a domain, a documentation site, renaming the repository, and the illustrations that are
still loaded from Plane's media server.
