/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TAIConversation } from "@plane/types";
// local imports
import { ComposerPopover } from "./popover";

const RADIUS = 7;
const LENGTH = 2 * Math.PI * RADIUS;
const WARN_AT = 70;
const DANGER_AT = 90;

/** A small ring showing how full the model's window is; the details open on a click. */
export function AssistantUsage({ conversation }: { conversation: TAIConversation }) {
  const { t, currentLocale } = useTranslation();
  const { usage, memories } = conversation;
  const total = usage.tokens_in + usage.tokens_out;
  if (!total) return null;

  const number = (value: number) => new Intl.NumberFormat(currentLocale).format(value);
  const share = usage.context_limit ? Math.min(100, Math.round((usage.context_tokens / usage.context_limit) * 100)) : 0;
  const color =
    share >= DANGER_AT ? "text-danger-primary" : share >= WARN_AT ? "text-warning-primary" : "text-accent-primary";

  return (
    <ComposerPopover
      label={t("assistant.usage.title", { share: number(share) })}
      trigger={
        <svg viewBox="0 0 18 18" className={`size-4.5 -rotate-90 ${color}`} aria-hidden data-share={share}>
          <circle cx="9" cy="9" r={RADIUS} fill="none" stroke="currentColor" strokeWidth="3" opacity="0.2" />
          <circle
            cx="9"
            cy="9"
            r={RADIUS}
            fill="none"
            stroke="currentColor"
            strokeWidth="3"
            strokeDasharray={`${(LENGTH * share) / 100} ${LENGTH}`}
          />
        </svg>
      }
    >
      {usage.context_limit > 0 && (
        <span className={share >= WARN_AT ? color : "text-primary"}>
          {t("assistant.usage.context", {
            used: number(usage.context_tokens),
            limit: number(usage.context_limit),
            share: number(share),
          })}
        </span>
      )}
      <span>{t("assistant.usage.tokens", { total: number(total) })}</span>
      <span>{t("assistant.usage.split", { in: number(usage.tokens_in), out: number(usage.tokens_out) })}</span>
      {usage.answered_by && <span>{t("assistant.usage.answered_by", { model: usage.answered_by })}</span>}
      {usage.compactions > 0 && <span>{t("assistant.usage.compacted", { times: number(usage.compactions) })}</span>}
      {memories.length > 0 && (
        <div className="flex flex-col gap-1 border-t border-subtle pt-2">
          <span className="text-body-xs-semibold text-primary">{t("assistant.usage.memories")}</span>
          <ul className="list-disc ps-4">
            {memories.map((memory) => (
              <li key={memory.number} dir="auto">
                {memory.note}
              </li>
            ))}
          </ul>
        </div>
      )}
    </ComposerPopover>
  );
}
