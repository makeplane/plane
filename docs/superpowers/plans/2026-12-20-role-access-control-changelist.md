# Role access control: changelist

Branch: `mkh/project-mindmap-role-access` (worktree `Planew-wt-role-access`, based on `2a59c3694`). Nothing is committed yet.

Spec: `docs/superpowers/specs/2026-12-20-role-access-control-design.md`
Plan: `docs/superpowers/plans/2026-12-20-role-access-control.md`

## Added

### Backend (`apps/api`)

- `plane/utils/access_policy.py`: the ten capability codes, the baseline matrix, `effective_allowed`, `effective_map`, `instance_ceiling`, `parse_rows`, `role_access_matrix_enabled`.
- `plane/db/models/access_policy.py` and migration `db/0157_access_policy`: `InstanceAccessPolicy` (god-mode ceiling) and `WorkspaceAccessPolicy` (workspace restriction). Unique per capability and role.
- `plane/billing/migrations/0041_register_role_access_matrix_flag`: registers the `role_access_matrix` flag, inactive, granted to every plan (the 0037 and 0040 convention).
- `plane/billing/api/views/access_policy.py` and route `admin/access-policy/` (GET, PUT): instance ceiling. The admin row is fixed on.
- `plane/app/views/workspace/access_policy.py` and routes `workspaces/<slug>/access-policy/` (GET, PUT, workspace admin only) and `workspaces/<slug>/access/effective/` (GET, any member).
- `plane/utils/project_roles.py`: `has_project_capability`, `has_workspace_capability`, `require_intake_withdraw_rights`. A restricted guest never gets a role-level capability.

### Frontend

- `apps/admin/app/(all)/(dashboard)/billing/access-policy/page.tsx`: god-mode matrix editor (route, billing tab).
- `apps/web/app/(all)/[workspaceSlug]/(settings)/settings/(workspace)/access/` (page, header): workspace access editor, admin only. Route in `app/routes/core.ts`.
- `apps/web/components/workspace/settings/access-policy-section.tsx`: the editor. Cells above the instance ceiling are locked.
- `apps/web/hooks/use-effective-capabilities.ts`: the hook. Falls back to the existing role checks until the server answers.
- `packages/services/src/billing/access-policy.ts`: `changedAccessRows`, `isWorkspaceCellOn`, `ACCESS_ADMIN_ROLE`.
- `packages/services`: `BillingService.getAccessPolicy` and `updateAccessPolicy`; `WorkspaceService.getAccessPolicy`, `updateAccessPolicy`, `getEffectiveAccess`.
- `packages/types`: the access matrix types, and `access` added to `TWorkspaceSettingsTabs`.
- `packages/constants`: the "access" workspace settings tab, in the Administration group, admin only.
- Locales: `workspace_settings.settings.access.*` (25 keys) in all 24 locales, in both `packages/i18n/src/locales` and `packages/i18n/locales`.

### Tests

- Backend unit: `test_access_policy_baseline`, `test_access_policy_effective`, `test_access_policy_model`.
- Backend billing: `test_role_access_matrix_flag`, `test_admin_access_policy`.
- Backend contract: `test_role_access_matrix_app`, `test_access_policy_endpoints`, `test_role_access_matrix_api`.
- Frontend: `packages/services/src/billing/access-policy.test.ts` (4 tests), `apps/web/hooks/use-effective-capabilities.test.ts` (4 tests).

## Modified

- `app/permissions/base.py`: `allow_permission` takes `capability=`. When set, the role check comes from the matrix.
- `app/permissions/page.py`: page delete goes through `page.delete`, scoped to the URL's project.
- Work item delete (`issue/base.py`, bulk delete, `module/base.py`, `cycle/base.py`): `work_item.delete`.
- `utils/issue_name_lock.py`: rename uses `work_item.rename`.
- `app/views/intake/base.py` and `api/views/intake.py`: decide uses `intake.decide`; withdraw uses `intake.withdraw_own` and needs current project membership.
- `app/views/time_tracking.py`: editing others' logs uses `time_log.edit_others`.
- `app/views/project/base.py` and `api/views/project.py`: create uses `project.create`.
- `app/views/workspace/invite.py`: invite uses `workspace.invite`.
- `app/views/workspace/base.py`: theme writes use `workspace.theme.manage`. Reads are unchanged.
- `db/models/__init__.py`, `billing/services/entitlements.py`: exports and the flag code constant.

## Behaviour changes

1. **Intake withdraw requires project membership.** Before, a creator who had left the project could still delete their own intake request. Now they cannot. This is the only change to today's behaviour from the default matrix. Owner to confirm.
2. **Restricted guests.** With guest view-all off, a role-level capability never applies to a guest. A ceiling cannot let a guest reach items they cannot see.
3. **Flag off means baseline.** With no `role_access_matrix` on the plan, every stored row is ignored. The app and the external API behave as before, apart from item 1.

## Not changed (defaults the owner approved)

The five excess items keep today's behaviour: member writes workspace themes, the creator can withdraw a pending intake request, member can create projects, member can invite (capped at own role), and guest can read spend values. Admins can restrict each one from the new settings page or god-mode.

## Open items

- **Project-level controls are not hidden in the UI yet.** The web endpoint answers for the workspace role only. Delete, rename and intake controls need a project-scoped answer, because a project manager's rights come from the project role. The server still enforces every rule.
- **Invite modal and project create button are not hidden in the UI yet.** Both still show. The server refuses them when restricted.
- **Guest write access cannot be widened.** The base permission classes refuse guest writes, so a ceiling row for a guest does not grant a write. Only read-side capabilities for guests can be widened.
- **Admin UI text is in Persian, as the admin app already is.** Web text uses the new locale keys.
- **Browser check.** The god-mode and workspace pages have not been opened in a browser against a running API.

## Verification

- Backend role-access suites (68 tests) pass in Docker (`kiri` context), including the existing manager and name-edit regressions.
- Full backend suite: see the run result reported with this change.
- `packages/services` vitest: 17 pass. `apps/web` hook test: 4 pass.
- `apps/admin` type check: clean. `apps/web` type check: no errors in changed files; the 3 remaining errors are in `members-list.tsx`, which is unchanged from HEAD.
- oxfmt and oxlint: clean on changed frontend files.
- i18n sync: the new keys are complete in all 24 locales. 60 `mindmap.*` keys (and 3 in `fa`) are missing in the locales, which predates this change.

## PO rationale (فارسی)

- **هدف:** هر نقش فقط کارهایی را انجام دهد که باید انجام دهد و از کارهای حساس محدود بماند. ادمین نمونه می‌تواند سقف را تعیین کند و ادمین ورک‌اسپیس فقط می‌تواند زیر آن سقف محدود کند.
- **ماتریس قابل تنظیم:** نقش‌های مدیر، عضو و مهمان در همه‌ی پنل‌ها با یک قانون کنترل می‌شوند، و پیش‌فرض همان رفتار فعلی است.
- **تغییر رفتاری:** کسی که از پروژه خارج شده دیگر نمی‌تواند درخواست ورودی خودش را حذف کند. این تنها تغییر در پیش‌فرض است و باید تأیید شود.
- **فیچرفلگ:** قابلیت با فلگ `role_access_matrix` در پلن‌ها کنترل می‌شود؛ وقتی فلگ خاموش است، رفتار قبلی برقرار است.
