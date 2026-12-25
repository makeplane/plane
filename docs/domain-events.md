# رویدادهای دامنه (`domain_events`)

هر تغییرِ ثبت‌شده در جدول‌های زیر نظر، یک ردیف در `domain_events` می‌سازد. ردیف را تریگر Postgres می‌نویسد، پس فرقی نمی‌کند تغییر از رابط، API عمومی، `queryset.update` یا وظیفهٔ پس‌زمینه باشد. اگر تراکنش برگردد، رویداد هم برمی‌گردد.

## شکل رویداد

| ستون | معنی |
| --- | --- |
| `id` | شمارهٔ افزایشی |
| `event_id` | شناسهٔ یکتا برای کنارگذاشتن تکرار |
| `type` | `<موجودیت>.created` / `updated` / `deleted` / `restored`، مثل `work_item.updated` |
| `workspace_id`، `project_id`، `entity_id` | محل تغییر |
| `previous`، `current`، `changed_fields` | مقدار قبلی و جدیدِ ستون‌های فهرست‌شده. متن‌های بلند هرگز کپی نمی‌شوند؛ فقط نامشان در `changed_fields` می‌آید. |
| `actor_type`، `actor_id` | `USER`، `AUTOMATION` یا `SYSTEM` |
| `origin` | `ui`، `api`، `space`، `task`، `automation`، `system` |
| `correlation_id`، `causation_event_id`، `chain_depth` | برای دنبال‌کردن و جلوگیری از حلقه |
| `published_at` | مصرف‌کننده بعد از تحویل پر می‌کند |

نوشتنِ بی‌تغییر رویداد نمی‌سازد. حذف نرم `deleted` است و حذف نهاییِ ردیفِ قبلاً حذف‌شده رویدادی ندارد.

**برای مصرف‌کننده:** ترتیب `id` ترتیب commit نیست. با `published_at IS NULL` بخوانید، نه با «`id` بزرگ‌تر از آخرین».

## زیر نظر گرفتن جدول تازه

یک `TableSpec` به `plane/events/registry.py` اضافه کنید. تریگرها بعد از هر `migrate` ساخته می‌شوند. تست `test_every_table_spec_matches_the_schema` نام ستون‌ها را بررسی می‌کند.

**حذف یا تغییر نام ستونِ زیر نظر:** `registry.py` را هم‌زمان اصلاح کنید. اگر همان مهاجرت بعد از تغییر ستون داده هم می‌نویسد، اول تریگرها را بردارید (`plane.events.sql.drop(schema_editor.connection)`)؛ بعد از `migrate` دوباره ساخته می‌شوند.

## نویسندهٔ تازه

درخواست‌ها و وظیفه‌های Celery خودکار برچسب می‌خورند. برای مسیر دیگر:

```python
from plane.events.context import event_context

with event_context(origin="automation", actor_type="AUTOMATION", chain_depth=1):
    ...
```

بدون `actor_type`، کاربر درخواست جاری ثبت می‌شود و اگر نباشد `SYSTEM`.

## روشن و خاموش

- متغیر `DOMAIN_EVENTS_ENABLED=0` و سپس `migrate`، تریگرها را برمی‌دارد.
- دستی: `python manage.py domain_events drop` یا `install` (داخل کانتینر).
- رویدادهای قدیمی‌تر از ۳۰ روز هر شب پاک می‌شوند.

## هاب رویداد (`apps/ai-hub`)

سرویس Rust که این جدول را می‌خواند و برای هر «تغییر وضعیت» وظیفه‌ای با **شناسهٔ رویداد** به صف Celery می‌گذارد. تصمیم با Django است (`engine.run_event`). بقیهٔ رویدادها فقط `published_at` می‌گیرند.

- ۱۶ پارتیشن بر پایهٔ ورک‌اسپیس؛ نسخه‌های هاب آن‌ها را مساوی تقسیم می‌کنند و ترتیب هر ورک‌اسپیس حفظ می‌شود.
- اگر صف قطع باشد رویداد علامت نمی‌خورد و بعداً تحویل می‌شود.
- رویدادِ قدیمی‌تر از ۲۴ ساعت قاعده‌ای اجرا نمی‌کند.
- TLS هنوز پشتیبانی نمی‌شود (`sslmode=require` و `amqps://`). برای دیتابیس یا صف بیرونیِ رمزشده باید اضافه شود.

**تنظیمات:** همان `DATABASE_URL` و `AMQP_URL` یا `RABBITMQ_*` که API دارد؛ `HUB_HEALTH_PORT` (۳۰۳۰)، `HUB_QUEUE` (`celery`).

**روشن‌کردن (دو قدم):**

1. هاب را با `WORKFLOW_EVENT_SOURCE=direct` بالا بیاورید تا رویدادهای انباشته را تخلیه کند (اثری ندارد).
2. وقتی `GET /health` کد ۲۰۰ داد و `oldest_pending_seconds` نزدیک صفر بود، مقدار را در `apps/api/.env` به `hub` تغییر دهید و API و ورکر را دوباره راه بیندازید.

برگشت فقط همین متغیر است.

**تست:** `docker compose -f docker-compose-test.yml run --rm --build hub-tests`

**عیب‌یابی:** `503` یعنی اتصال به دیتابیس یا صف نیست (لاگ هاب علت را می‌گوید). `partitions: 0` یعنی هاب دیگری همه را دارد و این یکی آماده‌به‌کار است. بالا رفتن `oldest_pending_seconds` یعنی تحویل عقب افتاده است.
