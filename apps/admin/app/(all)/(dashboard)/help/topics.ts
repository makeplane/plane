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
];
