# Projia Rebrand Implementation Plan

**Goal:** Users see Projia instead of Plane, send nothing to Plane, and can reach the source.

**Spec:** `docs/superpowers/specs/2026-12-12-projia-rebrand-design.md`

## Global Constraints

- License file, copyright headers, `@plane/*`, `X-Plane-*`, env vars, database names and migrations stay.
- No migration may result from the change (Django choice labels in `db/models` are not touched).
- No feature flag. No commit until the user asks.

## Review Focus

- Words that only look like the name (`Planes`, `PlaneLogo`, `X-Plane-Event`, `plane.so`) stay.
- Turkish suffixes and Korean particles agree with "Projia".
- A second run of the script changes nothing.
- No sentence claims something about Projia that was true of Plane (customer count, terms of service).

## Tasks

1. `scripts/rebrand.test.mjs` (rules and "nothing left"), then `scripts/rebrand.mjs` (`--check` lists, no flag
   rewrites). Run it. `pnpm check:brand` runs both.
2. Wordmark in `@plane/blocks` `PlaneLogo`/`PlaneLockup`, spinners, not-ready view, placeholder icons
   (`scripts/brand-icons.mjs`), manifests.
3. Remove Plane links, terms-of-service sentence, customer footer, telemetry push and its switches.
4. `SOURCE_CODE_URL` and the "Source code" link (web help menu and sign-in, space, admin), with tests.
5. Web, admin, space, i18n and API checks; look in the browser.
