/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TAIPlanStep } from "@plane/types";

const MARKS = { pending: "○", in_progress: "◐", done: "✓" } as const;
const COLORS = { pending: "text-tertiary", in_progress: "text-accent-primary", done: "text-success-primary" } as const;

/** The task's checklist, ticked as the assistant works through it. */
export function AssistantPlan({ steps }: { steps: TAIPlanStep[] }) {
  const { t, currentLocale } = useTranslation();
  if (steps.length === 0) return null;

  const number = new Intl.NumberFormat(currentLocale).format;
  const done = steps.filter((step) => step.status === "done").length;

  return (
    <details open className="border-t border-subtle px-3 py-2 text-body-xs-regular">
      <summary className="cursor-pointer text-body-xs-semibold text-primary">
        {t("assistant.plan.title", { done: number(done), total: number(steps.length) })}
      </summary>
      <ol className="flex max-h-36 flex-col gap-1 overflow-y-auto pt-1.5" aria-live="polite">
        {steps.map((step, index) => (
          // the list is rewritten as a whole, and two steps may read the same
          // oxlint-disable-next-line react/no-array-index-key
          <li key={index} className="flex items-start gap-2">
            <span className={COLORS[step.status]} aria-hidden>
              {MARKS[step.status]}
            </span>
            <span
              dir="auto"
              className={`min-w-0 break-words ${step.status === "done" ? "text-tertiary line-through" : "text-secondary"}`}
            >
              {step.text}
            </span>
            <span className="sr-only">{t(`assistant.plan.${step.status}`)}</span>
          </li>
        ))}
      </ol>
    </details>
  );
}
