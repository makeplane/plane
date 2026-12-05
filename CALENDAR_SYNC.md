# Google Calendar Sync — Implementation Notes

## Required Environment Variables

```
GOOGLE_CALENDAR_CLIENT_ID
GOOGLE_CALENDAR_CLIENT_SECRET
GOOGLE_CALENDAR_REDIRECT_URI
```

Set these in your local `.env` file. Never commit values.

---

## What Was Built and Changed

| File                                                                                          | Change                                                                                                                            |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `apps/api/plane/db/models/google_calendar.py`                                                 | New models: `GoogleCalendarToken` (stores OAuth tokens per user), `GoogleCalendarEvent` (maps issue → Google event ID per user)   |
| `apps/api/plane/db/models/__init__.py`                                                        | Registered the two new models                                                                                                     |
| `apps/api/plane/db/migrations/0126_google_calendar_token.py`                                  | Migration creating both tables                                                                                                    |
| `apps/api/plane/bgtasks/google_calendar_sync_task.py`                                         | Celery task `sync_issue_to_google_calendar` — creates/updates/deletes Google Calendar events asynchronously                       |
| `apps/api/plane/bgtasks/issue_activities_task.py`                                             | Hook at the end of `issue_activity` task: fires `sync_issue_to_google_calendar.delay(...)` for all connected assignees            |
| `apps/api/plane/app/views/google_calendar.py`                                                 | Four views: `GoogleCalendarConnectView`, `GoogleCalendarCallbackView`, `GoogleCalendarDisconnectView`, `GoogleCalendarStatusView` |
| `apps/api/plane/app/urls/user.py`                                                             | Four new URL patterns under `/api/users/me/google-calendar/`                                                                      |
| `apps/api/plane/settings/common.py`                                                           | Registered `plane.bgtasks.google_calendar_sync_task` in `CELERY_IMPORTS`                                                          |
| `apps/web/services/google_calendar.service.ts`                                                | Frontend API service: `getStatus`, `getAuthUrl`, `disconnect`                                                                     |
| `apps/web/components/settings/profile/content/pages/integrations/google-calendar-connect.tsx` | React component: Connect / Disconnect button with live status                                                                     |
| `apps/web/components/settings/profile/content/pages/integrations/root.tsx`                    | Profile settings page for Integrations tab                                                                                        |
| `apps/web/components/settings/profile/content/pages/integrations/index.ts`                    | Barrel export                                                                                                                     |
| `apps/web/components/settings/profile/content/pages/index.ts`                                 | Registered `integrations` lazy page                                                                                               |
| `packages/types/src/settings.ts`                                                              | Added `"integrations"` to `TProfileSettingsTabs` union                                                                            |
| `packages/constants/src/settings/profile.ts`                                                  | Added `integrations` entry to `PROFILE_SETTINGS` and `GROUPED_PROFILE_SETTINGS`                                                   |
| `packages/i18n/src/locales/en/settings.json`                                                  | Added `profile.actions.integrations` translation key                                                                              |

---

## Design Decisions

### Where the Connect button lives

The **Connect** button is in **Profile Settings → Integrations** (accessible to every user, not just workspace admins). This is the right place because:

- Google Calendar sync is per-user, not per-workspace.
- The workspace Integrations page is admin-only and is for workspace-level third-party integrations (GitHub, Jira, etc.).
- Profile Settings is where users manage their own accounts (API tokens, notifications, etc.).

---

## How Tokens Are Stored

`GoogleCalendarToken` (one row per user, `OneToOneField`):

- `access_token` — current short-lived Google access token
- `refresh_token` — long-lived token used to get new access tokens
- `token_expiry` — UTC datetime when the access token expires

On every sync the task checks `token_expiry - 5 minutes`; if expired it calls `creds.refresh(Request())` and writes the new token back before calling the Calendar API.

---

## How Issues Are Linked to Google Events

`GoogleCalendarEvent` (one row per `(user, issue)` pair):

- `google_event_id` — the ID Google assigns to the created event
- `user` + `issue` — unique together, so there is exactly one event per user per issue (no duplicates)

On update the task calls `events().update(...)` with the existing `google_event_id`. On delete/unassign/due-date-removal it calls `events().delete(...)` and removes the row.

---

## What Triggers Sync

The `issue_activity` Celery task already runs after every issue create/update/delete. At the end of that task, after activities are saved, we:

1. Collect all current assignee IDs for the issue.
2. Also include the actor (handles the "just unassigned" case).
3. Filter to only users who have a `GoogleCalendarToken`.
4. Fire `sync_issue_to_google_calendar.delay(issue_id, user_id)` for each.

The sync task itself decides whether to create, update, or delete the event based on the current state of the issue at execution time.

---

## How Google Failures Are Handled

- The sync task is fired with `.delay()` — it runs in a Celery worker, completely decoupled from the HTTP request that saved the issue. **Issue saves never wait for Google.**
- The entire sync task body is wrapped in `try/except`. Any exception (network error, expired token that can't refresh, quota exceeded) is logged at `WARNING` level and swallowed. The issue save is unaffected.
- Token refresh is attempted before every API call. If refresh fails, the exception is caught by the outer handler.

---

## What Was Left Unfinished / Next Steps

- **Backfill on connect** — when a user first connects, existing assigned issues with due dates are not synced. Next step: trigger a one-off backfill task in `GoogleCalendarCallbackView`.
- **Cycles as multi-day events** — not implemented. Would follow the same pattern: hook into cycle create/update/delete signals.
- **Per-project on/off switch** — not implemented. Would add a `ProjectGoogleCalendarSync` model and check it in the sync task.
- **Google → Plane sync** — out of scope per task spec.
- **Tests** — unit tests for `sync_issue_to_google_calendar` covering create/update/delete/no-token/error-swallowing cases.
- **Token encryption at rest** — `access_token` and `refresh_token` are stored as plain text. Production hardening should encrypt them (e.g. using `cryptography.fernet`).

-
