/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TAIUsage, TAIWorkspaceUsage } from "@plane/types";
// local imports
import { AI_WINDOWS } from "./shared";

type TProps = {
  title: string;
  usage: TAIUsage;
  blocked?: TAIWorkspaceUsage["blocked"];
};

export function AIUsageBars({ title, usage, blocked = {} }: TProps) {
  const { t, currentLocale } = useTranslation();
  const number = (value: number) => new Intl.NumberFormat(currentLocale).format(value);
  const moment = (value: string) =>
    new Intl.DateTimeFormat(currentLocale, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));

  return (
    <section className="flex flex-col gap-3">
      <h4 className="text-h6-medium text-primary">{title}</h4>
      <div className="grid gap-3 md:grid-cols-3">
        {AI_WINDOWS.map((window) => {
          const { limit, used, resets_at } = usage[window];
          const stopped = window in blocked || (limit !== null && used >= limit);
          const until = blocked[window] ?? resets_at;
          const share = limit ? Math.min((used / limit) * 100, 100) : stopped ? 100 : 0;
          return (
            <div key={window} className="flex flex-col gap-2 rounded-lg border border-subtle p-3">
              <span className="text-body-xs-medium text-secondary">
                {t(`workspace_settings.settings.ai_usage.window_${window}`)}
              </span>
              <span className="text-body-sm-semibold text-primary">
                {limit === null
                  ? t("workspace_settings.settings.ai_usage.used_no_cap", { used: number(used) })
                  : t("workspace_settings.settings.ai_usage.used_of", { used: number(used), limit: number(limit) })}
              </span>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-layer-2">
                <div
                  className={stopped ? "bg-red-500 h-full" : "h-full bg-accent-primary"}
                  style={{ width: `${share}%` }}
                />
              </div>
              {until && used + (stopped ? 1 : 0) > 0 && (
                <span className="text-body-xs-regular text-tertiary">
                  {t(
                    stopped
                      ? "workspace_settings.settings.ai_usage.used_up_until"
                      : "workspace_settings.settings.ai_usage.frees_at",
                    { time: moment(until) }
                  )}
                </span>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
