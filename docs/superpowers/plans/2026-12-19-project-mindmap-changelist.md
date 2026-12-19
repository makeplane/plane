# Projia Mindmap — Changelist

Branch: `mkh/project-mindmap` (base `fd0c59b3b`). Spec: `docs/superpowers/specs/2026-12-19-project-mindmap-design.md`.

## 1. Changelist

### Backend (apps/api)

Added:

- `plane/db/models/mindmap.py` — models `MindMap`, `MindMapNode`, `MindMapLink`
- `plane/db/migrations/0151_mindmap.py`
- `plane/utils/mindmap.py` — tree rules (one root, no cycles, same map/project, undirected links, subtree delete, fill-from-modules, serializer)
- `plane/app/views/mindmap/__init__.py`, `plane/app/views/mindmap/base.py` — endpoints (list/detail, nodes, links, fill-from-modules)
- `plane/app/urls/mindmap.py`
- Tests: `plane/tests/unit/models/test_mindmap_models.py`, `plane/tests/unit/utils/test_mindmap_rules.py`, `plane/tests/contract/app/test_mindmap_app.py`

Changed:

- `plane/db/models/__init__.py`, `plane/app/views/__init__.py`, `plane/app/urls/__init__.py` — registration only

### Billing flag

Added:

- `plane/billing/migrations/0038_register_project_mindmap_flag.py` — flag `project_mindmap` (boolean, category `project`), enabled on every plan, catalogue row `is_active=False`
- `plane/billing/tests/test_project_mindmap_flag.py` (includes the off-plan case and migration shape)

Changed:

- `plane/billing/services/entitlements.py` — `PROJECT_MINDMAP_FLAG_CODE` and `project_mindmap_rejection` (HTTP 403, `FEATURE_NOT_IN_PLAN_CODE`)

### Web (apps/web, packages/types)

Added:

- `apps/web/components/mindmap/` — `canvas.tsx`, `node-card.tsx`, `link-edge.tsx`, `module-picker.tsx`, `use-mindmap.ts`, `layout.ts`, `module-trigger.ts`, `progress.ts`, `zoom.ts`, `index.ts` and the tests `layout.test.ts`, `module-trigger.test.ts`, `progress.test.ts`, `zoom.test.ts`
- `apps/web/services/mindmap.service.ts`
- Pages: `.../projects/(detail)/[projectId]/mindmaps/(list)/{layout,header,page}.tsx` and `.../mindmaps/(detail)/{layout,header}.tsx`, `.../(detail)/[mindmapId]/page.tsx`
- `packages/types/src/mindmap.ts`

Changed:

- `apps/web/app/routes/core.ts` (routes), `apps/web/components/navigation/use-navigation-items.ts` and `apps/web/components/workspace/sidebar/project-navigation.tsx` (sidebar entry next to Modules), `packages/types/src/index.ts`

### i18n (packages/i18n)

Added: `locales/{en,fa}/mindmap.json` and `src/locales/{en,fa}/mindmap.json` (both folders, see memory note on the two locale trees).
Changed: `locales/{en,fa}/navigation.json`, `src/locales/{en,fa}/navigation.json`, `src/constants/namespaces.ts`.

Removed: nothing. New dependencies: none (plain React + SVG).

## 2. دلیل تغییرات (خواستهٔ PO)

- مدیر پروژه یک «نقشهٔ ذهنی» می‌خواست تا ایده و برنامه‌ریزی را کنار اجرا (ماژول‌ها) ببیند.
- هر گره می‌تواند به یک ماژول وصل شود و درصد پیشرفت زندهٔ آن را نشان دهد؛ پیشرفت روی گره ذخیره نمی‌شود تا هیچ‌وقت کهنه نشود.
- گره‌ها با خط‌چین و برچسب متنی به هم ارجاع می‌دهند، بدون اینکه ساختار درختی را بر هم بزنند.
- ماژولِ حذف یا بایگانی‌شده نامش را فاش نمی‌کند و فقط «در دسترس نیست» نشان داده می‌شود.
- فیچر با فیچرفلگ `project_mindmap` ثبت شده و برای همهٔ پلن‌ها فعال است.

## 3. راهنمای استفاده

1. از منوی کناری پروژه، کنار «ماژول‌ها»، وارد «نقشهٔ ذهنی» شوید و «نقشهٔ جدید» را بزنید.
2. برای افزودن گره، از منوی هر گره «افزودن فرزند» یا «افزودن هم‌سطح» را بزنید. اولین گره ریشه است.
3. داخل متن گره علامت `!` را تایپ کنید تا فهرست ماژول‌ها باز شود؛ با تایپ ادامهٔ نام فیلتر می‌شود. Enter یا کلیک، گره را به ماژول وصل می‌کند و بقیهٔ متن به‌صورت زیرعنوان می‌ماند.
4. برای ایجاد پیوند، دستگیرهٔ کناری گره را بکشید و روی گرهٔ دیگر رها کنید؛ روی خط‌چین کلیک کنید تا برچسبش را بنویسید یا حذفش کنید.
5. دکمهٔ «پر کردن از ماژول‌ها» یک بار سلسله‌مراتب ماژول‌ها را به‌صورت گره کپی می‌کند (اجرای دوباره چیزی اضافه نمی‌کند).
6. پس‌زمینه را بکشید تا جابه‌جا شوید و با چرخ ماوس یا دکمه‌ها زوم کنید.

## 4. محدودیت‌ها، موارد بررسی‌نشده و کارهای بعدی

- در مرورگر واقعی بررسی نشد: صفحات، کشیدن پیوند و انتخابگر `!` فقط با تایپ‌چک، تست واحد و تست قرارداد API پوشش داده شده‌اند (برای کاربر، اجرای دستی لازم است).
- کلیدهای جدید i18n (۲۰ کلید `mindmap.*`) در ۲۰ زبان دیگر ترجمه نشده‌اند و انگلیسی نمایش داده می‌شود؛ `sync:check` برای این زبان‌ها ۲۳ کلید گم‌شده می‌گوید.
- ۳ کلید `issue.progress.*` قبل از این شاخه هم در `fa` و بقیهٔ زبان‌ها کم بودند (مشکل قدیمی، دست نخورد).
- قفل همزمانی فقط روی ساخت گره و «پر کردن از ماژول‌ها» است؛ جابه‌جایی گره (PATCH) قفل ندارد (آخرین نوشتن برنده است).
- ردیف فیچرفلگ فعلاً غیرفعال است؛ تا وقتی اپراتور آن را فعال نکند، هیچ پلنی محدود نمی‌شود.
- مایگریشن‌های `db 0151` و `billing 0038` باید روی هر محیط (دمو، پروداکشن) اجرا شوند.
- ترجمهٔ فایل‌های JSON هدر لایسنس ندارند (JSON کامنت ندارد؛ فایل‌های مجاور هم ندارند).
- `pnpm check:format` در این چک‌اوت ویندوز (CRLF) برای همهٔ پکیج‌ها خطا می‌دهد، حتی فایل‌های دست‌نخوردهٔ این شاخه؛ هیچ فایل mindmap در فهرست نیست.

## 5. نتایج دقیق راستی‌آزمایی (اجرا شده در ۱۴۰۵/۰۹/۲۸ ≈ 2026-12-19)

Backend (کانتینر آزمون با `kiri compose -f docker-compose-test.yml run --rm api-tests ...`):

- سطح mindmap: `pytest plane/tests/unit/models/test_mindmap_models.py plane/tests/unit/utils/test_mindmap_rules.py plane/tests/contract/app/test_mindmap_app.py plane/billing/tests -v` → `657 passed in 617.20s`, بدون fail/error.
- مجموعهٔ کامل بک‌اند: `pytest -q` (کل مجموعه) → `3 failed, 2561 passed, 161 warnings in 4995.11s`. سه شکست، هر سه قدیمی و بی‌ارتباط با mindmap (کد تغییرکردهٔ این شاخه را لمس نمی‌کنند): `test_issue_audit_fields.py::TestIssuePatchAuditFields::test_patch_keeps_created_by` (ISSUE_NAME_EDIT_NOT_ALLOWED)، `test_work_item_log_app.py::test_spend_and_extra_estimate_values_are_activity`، `unit/views/test_routed_action_authorization.py::test_guard_rejected_routes_match_the_reviewed_manifest` (فقط `IssueViewSet.update`). با کامیت پایه مقایسه نشد (قضاوت از روی فایل‌های تغییرکرده).
- `python manage.py makemigrations --check --dry-run db billing` → `No changes detected in apps 'billing', 'db'`.
- `ruff check` روی ۱۵ فایل پایتون تغییرکرده → `All checks passed!`. `ruff format --check` → ۱۴ فایل تمیز؛ `plane/app/urls/__init__.py` فقط به‌خاطر یک خط خالی انتهای فایل که قبل از شاخه هم بود (دست‌نخورده، مشکل قدیمی).

Frontend:

- `apps/web: node_modules/.bin/tsc --noEmit` → exit 0 (صفر خطا). `packages/types: tsc --noEmit` → exit 0.
- `pnpm --filter web exec vitest run` → ۵۴ از ۵۵ فایل، ۲۹۹ تست پاس. یک فایل (`platform-preferences.test.tsx`) هنگام اجرا با خطای resolve برای `@plane/i18n` رد شد (حالت موقت `dist`)؛ اجرای تکی همان فایل: `1 passed`. به این شاخه مربوط نیست.
- `pnpm --filter @plane/i18n run sync:check` → en بدون کمبود؛ fa فقط ۳ کلید `issue.progress.*`؛ ۲۰ زبان دیگر ۲۳ کلید (۳ قدیمی + ۲۰ mindmap).
- `pnpm check` (با `--continue`) → `check:types` همه سبز؛ `check:lint` صفر خطا (فقط warning های قدیمی)؛ `check:format` برای همهٔ پکیج‌ها شکست می‌خورد (CRLF چک‌اوت ویندوز، `core.autocrlf=true`)، هیچ فایل mindmap در فهرست نیست و چیزی که این شاخه ایجاد کرده باشد پیدا نشد.
- پس از اجرا: `packages/types/dist/index.mjs` و `packages/constants/dist/index.mjs` موجودند و `curl http://localhost:3000/` → 200.
