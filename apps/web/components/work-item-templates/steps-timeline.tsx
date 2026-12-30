/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
// local imports
import type { TStepDraft } from "./helper";
import { totalDays } from "./helper";

const WEEK = 5;

/** The steps as bars over working days from an unknown start date. A line stands after every fifth day. */
export function StepsTimeline({ steps }: { steps: TStepDraft[] }) {
  const { t } = useTranslation();
  const total = Math.max(totalDays(steps), 1);
  const percent = (days: number) => `${(days / total) * 100}%`;

  return (
    <section className="flex flex-col gap-2 rounded-lg border border-subtle p-4" data-template-timeline>
      <h4 className="text-body-sm-medium text-primary">
        {t("work_item_template.timeline")}
        <span className="ml-2 text-caption-md-regular text-tertiary">
          {t("work_item_template.workdays", { count: totalDays(steps) })}
        </span>
      </h4>
      <p className="text-caption-md-regular text-tertiary">{t("work_item_template.timeline_hint")}</p>
      <ol className="flex flex-col gap-2">
        {steps.map((step, index) => {
          const start = step.start_offset_days ?? 0;
          const days = Math.max(step.duration_days ?? 1, 1);
          return (
            <li key={step.key} className="flex flex-col gap-1">
              <div className="flex justify-between gap-2 text-caption-md-regular text-secondary">
                <span className="truncate">
                  {index + 1}. {step.name.trim() || "—"}
                </span>
                <span className="shrink-0 text-tertiary">
                  {t("work_item_template.day", { day: days > 1 ? `${start}–${start + days - 1}` : start })}
                </span>
              </div>
              <div
                className="h-2 overflow-hidden rounded-sm bg-layer-1"
                // week lines only while they stay apart from each other
                style={
                  total <= WEEK * 20
                    ? {
                        backgroundImage:
                          "linear-gradient(to right, transparent calc(100% - 1px), var(--border-color-strong) 0)",
                        backgroundSize: `${percent(WEEK)} 100%`,
                      }
                    : undefined
                }
              >
                <div
                  className="h-full min-w-1 rounded-sm bg-accent-primary"
                  style={{ marginInlineStart: percent(start), width: percent(days) }}
                />
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
