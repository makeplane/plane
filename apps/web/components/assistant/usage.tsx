/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TAIChatUsage } from "@plane/types";

/** What this chat has used, and how full the model's window was on its latest call. */
export function AssistantUsage({ usage }: { usage: TAIChatUsage }) {
  const { t, currentLocale } = useTranslation();
  const total = usage.tokens_in + usage.tokens_out;
  if (!total) return null;

  const number = (value: number) => new Intl.NumberFormat(currentLocale).format(value);
  const share = usage.context_limit ? Math.min(100, Math.round((usage.context_tokens / usage.context_limit) * 100)) : 0;

  return (
    <div className="flex flex-col gap-1 border-t border-subtle px-3 py-1.5 text-body-xs-regular text-tertiary">
      <div className="flex flex-wrap justify-between gap-x-3">
        <span title={t("assistant.usage.split", { in: number(usage.tokens_in), out: number(usage.tokens_out) })}>
          {t("assistant.usage.tokens", { total: number(total) })}
        </span>
        {usage.context_limit > 0 && (
          <span>
            {t("assistant.usage.context", {
              used: number(usage.context_tokens),
              limit: number(usage.context_limit),
              share: number(share),
            })}
          </span>
        )}
      </div>
      {usage.context_limit > 0 && (
        <div className="h-1 overflow-hidden rounded-full bg-surface-2" aria-hidden>
          <div className="h-full bg-accent-primary" style={{ width: `${share}%` }} />
        </div>
      )}
      {usage.answered_by && <span>{t("assistant.usage.answered_by", { model: usage.answered_by })}</span>}
    </div>
  );
}
