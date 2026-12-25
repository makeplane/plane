/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** The instance admin's guides. Each text is `[Persian, English]` so the two cannot drift apart. */
type TText = readonly [fa: string, en: string];

export type THelpTopic = {
  id: string;
  /** The screen the guide is about. */
  href: string;
  title: TText;
  sections: { title: TText; body: TText[] }[];
};

export const HELP_TOPICS: THelpTopic[] = [
  {
    id: "ai-workers",
    href: "/ai-workers/",
    title: ["سرورهای ورکر هوش مصنوعی", "AI worker servers"],
    sections: [
      {
        title: ["ورکر چیست؟", "What is a worker?"],
        body: [
          [
            "ورکر برنامهٔ کوچکی است که درخواست‌های هوش مصنوعی را اجرا می‌کند. هرچه درخواست هم‌زمان بیشتر شود، با افزودن سرور ظرفیت را بالا می‌برید.",
            "A worker is a small program that runs AI requests. When more requests arrive at once, you add servers to raise capacity.",
          ],
          [
            "نصب Projia یک «ورکر داخلی» دارد که خودش وصل می‌شود. تا وقتی همان کافی است لازم نیست سروری اضافه کنید.",
            "Every installation has a built-in worker that connects by itself. You need no other server while it is enough.",
          ],
        ],
      },
      {
        title: ["افزودن سرور", "Adding a server"],
        body: [
          [
            "۱. روی سرور تازه Docker نصب باشد. ۲. در همین پنل یک نام بنویسید و «افزودن سرور» را بزنید. ۳. دستور نمایش‌داده‌شده را کپی و روی سرور تازه اجرا کنید. ۴. چند ثانیه بعد وضعیت «آنلاین» می‌شود.",
            "1. Install Docker on the new server. 2. Type a name here and press “Add server”. 3. Copy the command shown and run it on the new server. 4. Within seconds its status turns “Online”.",
          ],
          [
            "توکن داخل دستور فقط یک بار و تا ۱۵ دقیقه کار می‌کند و دوباره نمایش داده نمی‌شود. اگر منقضی شد، سرور را حذف و دوباره اضافه کنید.",
            "The token in the command works once, for 15 minutes, and is not shown again. If it expires, delete the server and add it again.",
          ],
          [
            "ورکر خودش به Projia وصل می‌شود؛ لازم نیست پورتی روی سرور باز کنید. آدرسی که وصل می‌شود در متغیر AI_HUB_PUBLIC_URL تعیین می‌شود و از بیرون شبکه باید https باشد.",
            "The worker connects out to Projia, so no port has to be opened on the server. The address it connects to is set by AI_HUB_PUBLIC_URL and must be https from outside your network.",
          ],
        ],
      },
      {
        title: ["وضعیت‌ها", "Statuses"],
        body: [
          ["آنلاین: وصل است و کار می‌گیرد.", "Online: connected and taking work."],
          ["در انتظار اتصال: دستور هنوز اجرا نشده است.", "Waiting: the command has not been run yet."],
          ["توکن منقضی: ۱۵ دقیقه گذشته است.", "Token expired: the 15 minutes passed."],
          ["آفلاین: بیش از ۱۵ ثانیه خبری از آن نرسیده است.", "Offline: nothing has been heard from it for 15 seconds."],
          [
            "در حال تخلیه: کارهای فعلی را تمام می‌کند و کار تازه نمی‌گیرد.",
            "Draining: finishes its jobs, takes no new ones.",
          ],
          ["غیرفعال: اتصالش قطع می‌شود.", "Disabled: it is disconnected."],
          [
            "نیاز به به‌روزرسانی: نسخهٔ ورکر با سامانه نمی‌خواند و کار نمی‌گیرد. ایمیج آن را به‌روز کنید.",
            "Needs update: its version does not match and it gets no work. Update its image.",
          ],
        ],
      },
      {
        title: ["تنظیم‌ها و عملیات", "Settings and actions"],
        body: [
          [
            "جایگاه: بیشترین کار هم‌زمان این سرور، از ۱ تا ۶۴، پیش‌فرض ۴. تغییرش فوراً اثر می‌کند.",
            "Slots: how many jobs this server runs at once, 1 to 64, 4 by default. A change applies at once.",
          ],
          [
            "آزمایش: یک کار کوچک به همان سرور می‌فرستد و زمان رفت‌وبرگشت را نشان می‌دهد.",
            "Test: sends a small job to that server and shows how long it took.",
          ],
          [
            "برای خاموش‌کردن بی‌دردسر: اول «تخلیه»، وقتی کار در حال اجرا صفر شد سرور را خاموش یا حذف کنید.",
            "To retire a server safely: drain it first, then switch it off or delete it once nothing is running.",
          ],
          [
            "حذف، اعتبارنامهٔ سرور را باطل می‌کند. ورکر داخلیِ وصل‌شده حذف نمی‌شود؛ آن را غیرفعال کنید.",
            "Deleting revokes the server's credential. A connected built-in worker cannot be deleted; disable it.",
          ],
        ],
      },
      {
        title: ["خطاهای رایج", "Common problems"],
        body: [
          [
            "در انتظار می‌ماند: با «docker logs projia-ai-worker» روی سرور تازه خطا را ببینید؛ معمولاً آدرس هاب در دسترس نیست.",
            "Stays waiting: run “docker logs projia-ai-worker” on the new server; usually the hub address is unreachable.",
          ],
          [
            "همه آفلاین‌اند: سرویس event-hub را روی سرور اصلی بررسی کنید. کار عادی Projia متوقف نمی‌شود.",
            "Everything offline: check the event-hub service on the main server. The rest of Projia keeps working.",
          ],
          [
            "قطع سرور وسط کار: کار به سرور دیگری داده می‌شود، حداکثر سه بار.",
            "A server lost mid-job: the job moves to another server, three attempts at most.",
          ],
        ],
      },
    ],
  },
  {
    id: "ai-models",
    href: "/ai/",
    title: ["سرویس‌دهنده و مدل‌های هوش مصنوعی", "AI services and models"],
    sections: [
      {
        title: ["اینجا چه می‌کنید؟", "What is this for?"],
        body: [
          [
            "سرویس هوش مصنوعی‌ای را که Projia از آن استفاده می‌کند معرفی می‌کنید. هر سرویس سازگار با OpenAI کار می‌کند، مثل DeepSeek یا مدلی که خودتان میزبانی می‌کنید.",
            "You tell Projia which AI service to use. Any OpenAI-compatible service works, such as DeepSeek or a model you host.",
          ],
          [
            "درخواست‌ها را ورکرها می‌فرستند؛ پس دست‌کم یک سرور در صفحهٔ «سرورهای هوش مصنوعی» باید آنلاین باشد.",
            "Workers send the requests, so at least one server on the “AI servers” page must be online.",
          ],
        ],
      },
      {
        title: ["قدم‌به‌قدم", "Step by step"],
        body: [
          [
            "۱. «افزودن سرویس‌دهنده»: نام، آدرس پایه (برای DeepSeek: https://api.deepseek.com) و کلید API. ۲. در همان فرم برای هر مدل، شناسهٔ اصلی (مثلاً deepseek-chat)، برچسبی که کاربران می‌بینند و توانایی‌هایش را بنویسید؛ برای مدل دوم «افزودن مدل» را بزنید. ۳. «ذخیرهٔ تغییرات»، سپس «آزمایش» کنار هر مدل؛ باید پاسخ و زمان را ببینید.",
            "1. “Add a service”: a name, the base URL (for DeepSeek: https://api.deepseek.com) and the API key. 2. In the same form give each model its id at the service (e.g. deepseek-chat), the label people see and what it can do; “Add model” adds another. 3. Save, then press “Test” next to each model; you should see a reply and the time it took.",
          ],
          [
            "کلید رمزشده ذخیره می‌شود و دیگر نمایش داده نمی‌شود. اگر آدرس را عوض کنید باید کلید را دوباره وارد کنید.",
            "The key is stored encrypted and never shown again. If you change the address, enter the key again.",
          ],
        ],
      },
      {
        title: ["مدل‌ها و دسترسی‌ها", "Models and who may use them"],
        body: [
          [
            "برچسب: نامی که کاربران در انتخاب مدل می‌بینند؛ نام سرویس و شناسهٔ اصلی را نمی‌بینند. تصویر، ویدیو و بارگذاری سند: توانایی مدل را اعلام می‌کند و کنار نام مدل نشان داده می‌شود. (فرستادن فایل در گفتگو هنوز ساخته نشده است.) مدلی که «ابزار» ندارد در دستیار گفتگو نمی‌آید.",
            "Label: the name people see when choosing; they do not see the service or the model id. Images, video and document upload declare what the model can take and show next to its name. (Sending files in a chat is not built yet.) A model without tool calls is not offered in the assistant.",
          ],
          [
            "خاموش کردن مدل در اینجا آن را برای همه برمی‌دارد. مدیر هر ورک‌اسپیس در تنظیمات ← مصرف هوش مصنوعی می‌تواند مدل‌ها را برای ورک‌اسپیس خود و برای هر عضو خاموش کند. فلگ ai_model_access (پیش‌فرض روشن در همهٔ پلن‌ها) مشخص می‌کند کدام پلن این کلیدها را دارد.",
            "Switching a model off here removes it for everyone. Each workspace's managers can switch models off for their workspace and for one member, under Settings → AI usage. The ai_model_access flag (on in every plan by default) decides which plans have these switches.",
          ],
        ],
      },
      {
        title: ["معنی تنظیم‌ها", "What the settings mean"],
        body: [
          [
            "ترتیب پیش‌فرض: مدل‌هایی که کارهای اصلی را انجام می‌دهند. اول شمارهٔ ۱ امتحان می‌شود و اگر پاسخ ندهد شمارهٔ ۲. این ترتیب فقط وقتی به کار می‌رود که کاربر «خودکار» را انتخاب کرده باشد.",
            "Default order: the models that do the main work. Number 1 is tried first, then 2 if it does not answer. The order only matters when a person leaves the choice on “Automatic”.",
          ],
          [
            "ترتیب کوچک: مدل‌های ارزان‌تر برای کارهای کوچک مثل تشخیص خواستهٔ کاربر.",
            "Small order: cheaper models for small tasks such as working out what a user wants.",
          ],
          [
            "بیشترین درخواست هم‌زمان (پیش‌فرض ۸) و در دقیقه (پیش‌فرض ۰، بی‌حد): وقتی پر باشد، درخواست در صف می‌ماند. طبق محدودیت قرارداد خود با سرویس تنظیم کنید.",
            "Most at once (8 by default) and a minute (0, no limit): when full, requests wait in the queue. Set them to your agreement with the service.",
          ],
          [
            "آدرس داخل شبکه: آدرس‌های داخلی به‌طور پیش‌فرض رد می‌شوند. فقط برای مدلی که خودتان میزبانی می‌کنید روشن کنید.",
            "Inside the network: internal addresses are refused by default. Turn this on only for a model you host.",
          ],
        ],
      },
      {
        title: ["دستیار گفتگو", "The assistant"],
        body: [
          [
            "دستیار به دست‌کم یک مدل فعال با «ابزار» روشن نیاز دارد، و دست‌کم یک سرور هوش مصنوعی آنلاین. بدون این‌ها دکمهٔ دستیار پیام «هنوز تنظیم نشده» نشان می‌دهد.",
            "The assistant needs at least one enabled model with tool calls on, and at least one AI server online. Without them its panel says it is not set up yet.",
          ],
          [
            "فلگ ai_assistant (پیش‌فرض روشن در همهٔ پلن‌ها) مشخص می‌کند کدام پلن دستیار دارد. دستیار با مجوزهای همان کاربر کار می‌کند و هر تغییر را قبل از اجرا از او تأیید می‌گیرد. ادمین گفتگوهای کاربران را نمی‌بیند.",
            "The ai_assistant flag (on in every plan by default) decides which plans have it. It works with the user's own permissions and asks them before every change. Admins do not see users' chats.",
          ],
          [
            "پاسخ‌گویی در کانتینر assistant-worker انجام می‌شود. برای کاربران هم‌زمان بیشتر، تعداد این کانتینر یا ASSISTANT_CONCURRENCY (پیش‌فرض ۱۶) و تعداد جایگاه سرورهای هوش مصنوعی را بالا ببرید.",
            "Turns run in the assistant-worker container. For more people at once, add containers or raise ASSISTANT_CONCURRENCY (16 by default), and the slots of your AI servers.",
          ],
        ],
      },
      {
        title: ["خطاهای رایج", "Common problems"],
        body: [
          [
            "«No AI worker is online»: سرویس ai-worker را روشن کنید یا سروری اضافه کنید.",
            "“No AI worker is online”: start the ai-worker service or add a server.",
          ],
          [
            "HTTP 401: کلید اشتباه است. HTTP 404: آدرس پایه یا شناسهٔ مدل اشتباه است. HTTP 402 یا 429: اعتبار یا سقف سرویس تمام شده است.",
            "HTTP 401: wrong key. HTTP 404: wrong base URL or model id. HTTP 402 or 429: your credit or limit at the service is used up.",
          ],
          [
            "«the provider key cannot be opened»: مقدار SECRET_KEY سرویس event-hub با API یکی نیست.",
            "“the provider key cannot be opened”: the event-hub service's SECRET_KEY differs from the API's.",
          ],
        ],
      },
    ],
  },
  {
    id: "ai-quota",
    href: "/ai-quota/",
    title: ["سهمیهٔ توکن", "Token quota"],
    sections: [
      {
        title: ["اینجا چه می‌کنید؟", "What is this for?"],
        body: [
          [
            "تعیین می‌کنید سامانه و هر ورک‌اسپیس در هر بازه چقدر توکن مصرف کند و مصرف را می‌بینید.",
            "You set how many tokens the platform and each workspace may use in each window, and see what is used.",
          ],
          [
            "سه لایه هم‌زمان برقرار است: ظرفیت سامانه، سهم ورک‌اسپیس، و سقف عضو (که مدیر ورک‌اسپیس تعیین می‌کند). سه بازه: ۵ ساعت شناور، روز و هفته.",
            "Three layers apply at once: platform capacity, workspace share and member cap (set by the workspace manager). Three windows: a sliding 5 hours, the day and the week.",
          ],
        ],
      },
      {
        title: ["قدم‌به‌قدم", "Step by step"],
        body: [
          [
            "۱. ظرفیت واقعی سرویس خود را در «ظرفیت واقعی سامانه» بنویسید (خالی یعنی بی‌سقف). ۲. سهم پیش‌فرض را بررسی کنید: ۲۰۰ هزار، ۱ میلیون و ۴ میلیون. ۳. برای سهم هر پلن، مقدار فلگ‌های ai_tokens_5h، ai_tokens_daily و ai_tokens_weekly را در «پلن و دسترسی» تغییر دهید. ۴. اگر ورک‌اسپیسی سهم دیگری لازم دارد، در فهرست پایین عدد اختصاصی بدهید.",
            "1. Enter your service's real capacity under “Real capacity” (empty means no cap). 2. Check the default shares: 200k, 1M and 4M. 3. For each plan's share, change the ai_tokens_5h, ai_tokens_daily and ai_tokens_weekly flags under “Plans and access”. 4. If one workspace needs something else, give it its own figure in the list below.",
          ],
          [
            "مثال: سرویس شما روزی ۵۰ میلیون توکن می‌دهد و ۱۰۰ ورک‌اسپیس با سهم روزانهٔ ۱ میلیون دارید. ظرفیت روزانه را ۵۰ میلیون بگذارید تا هیچ‌وقت از قرارداد بیشتر مصرف نشود.",
            "Example: your service gives 50M tokens a day and you have 100 workspaces with 1M a day. Set daily capacity to 50M so you never pass your agreement.",
          ],
        ],
      },
      {
        title: ["معنی تنظیم‌ها", "What the settings mean"],
        body: [
          [
            "ترتیب سهم ورک‌اسپیس: عدد اختصاصی شما، وگرنه عدد پلن، وگرنه پیش‌فرض. خاموش‌کردن فلگ برای یک پلن یعنی سهم صفر.",
            "A workspace's share: your own figure, else the plan's, else the default. Switching the flag off for a plan means zero.",
          ],
          [
            "پیش از هر درخواست، ورودی تخمینی به‌علاوهٔ حداکثر خروجی مدل کنار گذاشته می‌شود و بعد از پاسخ به مصرف واقعی تسویه می‌شود. درخواست ناموفق حساب نمی‌شود.",
            "Before each request the estimated input plus the model's longest output is held, then settled to the real usage. A failed request costs nothing.",
          ],
          [
            "روز و هفته طبق ساعت تهران و شروع هفته از شنبه است.",
            "The day and week follow Tehran time, and the week starts on Saturday.",
          ],
        ],
      },
      {
        title: ["سیاست فروش و ازدحام", "Sales and congestion policies"],
        body: [
          [
            "«فروخته‌شده» یعنی مجموع سهم پلنِ اشتراک‌های فعال به‌علاوهٔ ماندهٔ بسته‌ها. خرید تازه وقتی رد می‌شود که: بدون فروش اضافه: فروخته‌شده از ظرفیت بیشتر شود؛ ضریب فروش (پیش‌فرض، ۲): از ظرفیت × ضریب بیشتر شود؛ مصرف واقعی: اوج مصرف N روز اخیر از درصد تعیین‌شده بگذرد؛ آزاد با هشدار: هیچ‌وقت؛ توقف فروش: همیشه. تمدید اشتراک هیچ‌وقت رد نمی‌شود. بدون ظرفیت تعیین‌شده چیزی رد نمی‌شود.",
            "“Sold” is the plan shares of running subscriptions plus what is left in packs. A new purchase is refused: no overselling: when sold passes capacity; factor (default, 2): when it passes capacity × factor; real usage: when the peak of the last N days passes the set percent; open: never; stopped: always. Renewals are never refused. Without a capacity nothing is refused.",
          ],
          [
            "وقتی سامانه شلوغ است: نوبت چرخشی (پیش‌فرض)، اولویت با پلن بالاتر، یا رد فوری. در دو حالت اول کار پس‌زمینه پشت کار کاربران می‌ماند و هر ورک‌اسپیس سقف هم‌زمانی دارد (پیش‌فرض ۴).",
            "When busy: take turns (default), higher plans first, or refuse at once. In the first two, background work waits behind people and each workspace has a concurrency cap (4 by default).",
          ],
        ],
      },
      {
        title: ["بسته‌های توکن", "Token packs"],
        body: [
          [
            "«افزودن بسته»: نام، تعداد توکن و قیمت. مدیر ورک‌اسپیس آن را از کیف پول می‌خرد. وجه بسته برگشت‌پذیر نیست. تغییر بسته روی خریدهای قبلی اثری ندارد.",
            "“Add a pack”: a name, tokens and a price. The workspace admin buys it from the wallet. A pack is not refundable. Editing it does not change earlier purchases.",
          ],
          [
            "پیش‌فرض‌ها: بعد از سهم پلن مصرف می‌شود، از لحظهٔ خرید ۳۰ روز اعتبار دارد، از سقف‌های ورک‌اسپیس آزاد است و سقف عضو برقرار می‌ماند. ظرفیت سامانه همیشه برقرار است. بسته‌ای که زودتر منقضی می‌شود اول مصرف می‌شود.",
            "Defaults: spent after the plan's share, valid 30 days from purchase, free of workspace limits, member caps apply. Platform capacity always applies. The pack that ends soonest is spent first.",
          ],
        ],
      },
      {
        title: ["خطاهای رایج", "Common problems"],
        body: [
          [
            "«ai_quota_exhausted»: سقف یکی از لایه‌ها پر است؛ پاسخ، لایه و بازه و زمان آزادشدن را می‌گوید.",
            "“ai_quota_exhausted”: one layer is full; the answer names the layer, window and when it comes free.",
          ],
          [
            "اگر Valkey در دسترس نباشد هیچ درخواستی فرستاده نمی‌شود. شمارنده‌ها خودکار از دفتر مصرف بازساخته می‌شوند.",
            "When Valkey cannot be reached no request is sent. The counters rebuild themselves from the usage ledger.",
          ],
        ],
      },
    ],
  },
];
