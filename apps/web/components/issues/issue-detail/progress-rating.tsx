/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TWorkItemProgress } from "@plane/types";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// helpers
import {
  WORK_ITEM_PROGRESS_STEPS,
  getProgressAfterCircleClick,
  getProgressColor,
  isProgressCircleFilled,
} from "@/helpers/work-item-progress";

type Props = {
  value: TWorkItemProgress;
  disabled?: boolean;
  onChange: (value: TWorkItemProgress) => void;
};

/**
 * Five circles that behave like a star rating. Circle n sets n * 20, circles up to the chosen one
 * fill, and clicking the current value again clears it to 0.
 *
 * Each circle is a label around a real checkbox, so it keeps checkbox semantics. The number is
 * shown inside a circle on hover, and inside the chosen circle all the time.
 */
export function IssueProgressRating(props: Props) {
  const { value, disabled = false, onChange } = props;
  // i18n
  const { t } = useTranslation();

  return (
    <div role="group" aria-label={t("issue.progress.group_label")} className="flex items-center gap-1.5">
      {WORK_ITEM_PROGRESS_STEPS.map((step) => {
        const filled = isProgressCircleFilled(value, step);
        const isChosen = value === step;
        const color = getProgressColor(step);
        const label = t("issue.progress.set_to", { value: step });
        return (
          <label
            key={step}
            title={label}
            style={{
              borderColor: color,
              backgroundColor: filled ? color : "transparent",
            }}
            className={cn(
              "group relative inline-flex size-6 shrink-0 items-center justify-center rounded-full border-2 transition-colors",
              "has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-accent-strong has-[:focus-visible]:ring-offset-1",
              {
                "cursor-pointer hover:opacity-80": !disabled,
                "cursor-not-allowed": disabled,
              }
            )}
          >
            <input
              type="checkbox"
              className="sr-only"
              checked={filled}
              disabled={disabled}
              aria-label={label}
              onChange={() => onChange(getProgressAfterCircleClick(value, step))}
            />
            <span
              aria-hidden="true"
              className={cn(
                "pointer-events-none text-[7px] leading-none font-semibold text-[#374151] opacity-0 transition-opacity group-hover:opacity-100",
                { "opacity-100": isChosen }
              )}
            >
              {step}
            </span>
          </label>
        );
      })}
    </div>
  );
}
