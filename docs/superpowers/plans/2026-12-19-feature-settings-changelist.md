# Feature Settings — چنج‌لیست

شاخه: `mkh/feature-settings-page`

## چه چیزی تغییر کرد

**اضافه شد**

- صفحهٔ جدید «Feature Settings» در تنظیمات پروژه، زیر منوی Features (مسیر `/features/settings`) با پنج باکس: Enable modules / cycles / views / pages / intake.
- هر باکس همان کامپوننت قبلی را دارد (`ProjectSettingsFeatureControlItem`): همان فیلد پروژه، همان درخواست API، همان توست، و فقط ادمین پروژه می‌تواند تغییر دهد.
- فهرست پنج سوئیچ در `feature-toggles.ts` و تست آن در `feature-toggles.test.ts`.
- ریدایرکت آدرس‌های قدیمی `/features/cycles|views|pages|intake` به صفحهٔ جدید (لینک‌ها و بوکمارک‌های قدیمی نمی‌شکنند).
- متن‌های جدید در en و fa، در هر دو پوشهٔ `packages/i18n/locales` و `packages/i18n/src/locales` (یکسان).

**تغییر کرد**

- منوی کناری: ردیف «Feature Settings» اول Features آمد؛ «Modules» و «Time tracking» سر جای خود ماندند.

**حذف شد**

- صفحه، هدر و مسیر جداگانهٔ cycles، views، pages و intake و ردیف‌های منوی آن‌ها (`features_cycles|views|pages|intake`).
- آیکن‌ها، آدرس‌های مستندات و کلیدهای ترجمهٔ بی‌استفادهٔ آن چهار صفحه (`title`، `short_title`، `description`) در همهٔ زبان‌ها.

**تصمیم دربارهٔ Modules**

صفحهٔ جداگانهٔ Modules نگه داشته شد، چون فقط سوئیچ نیست و تنظیم سطوح ماژول (Epic / Story / Feature) هم دارد. سوئیچ «Enable modules» در صفحهٔ جدید هم هست و هر دو یک فیلد را عوض می‌کنند.

## دلیل (خواستهٔ PO)

به‌جای چند صفحهٔ جدا که هر کدام فقط یک سوئیچ داشت، همهٔ سوئیچ‌ها یک‌جا باشند تا ادمین پروژه سریع‌تر ویژگی‌ها را روشن و خاموش کند.

## فیچرفلگ

این تغییر قابلیت جدیدی نیست؛ فقط جای سوئیچ‌های موجود را عوض می‌کند. پس فیچرفلگ جدیدی ثبت نشد.
