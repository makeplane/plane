/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { DateRangeSelect } from "@plane/blocks/property-select";
import { useTranslation } from "@plane/i18n";
import { cn, renderFormattedPayloadDate } from "@plane/utils";
// components
import { FEATURE_NOT_IN_PLAN_CODE } from "@/components/teams/team-errors";
// hooks
import { useUserProfile } from "@/hooks/store/user";
// local imports
import { TeamDashboardService } from "./service";
import { TeamDashboardView } from "./view";

const dashboardService = new TeamDashboardService();

const PRESETS = [30, 90];
/** the longest range the server accepts */
const MAX_DAYS = 366;

type TRange = { from: Date; to: Date };
type TFailure = { status?: number; code?: string };

const daysBefore = (date: Date, days: number) => new Date(date.getFullYear(), date.getMonth(), date.getDate() - days);

const lastDays = (days: number): TRange => {
  const today = new Date();
  return { from: daysBefore(today, days - 1), to: today };
};

const dayOf = (date: Date) => renderFormattedPayloadDate(date) as string;

export const TeamDashboardRoot = observer(function TeamDashboardRoot({ workspaceSlug }: { workspaceSlug: string }) {
  const { t } = useTranslation();
  const { data: userProfile } = useUserProfile();
  const [range, setRange] = useState<TRange>(() => lastDays(PRESETS[0]));
  const from = dayOf(range.from);
  const to = dayOf(range.to);

  const { data, error, isLoading, mutate } = useSWR(
    ["teamDashboard", workspaceSlug, from, to],
    // the answer remembers what it was asked, to tell it apart from a newer choice
    async () => ({ from, to, report: await dashboardService.retrieve(workspaceSlug, { from, to }) }),
    {
      keepPreviousData: true,
      // a refusal will not change by asking again
      shouldRetryOnError: (failure: TFailure) => failure.status !== 403,
    }
  );

  const failure = error as TFailure | undefined;
  if (failure?.status === 403)
    return (
      <div className="p-4 text-body-sm-regular text-secondary md:p-6">
        {t(failure.code === FEATURE_NOT_IN_PLAN_CODE ? "team_dashboard.not_in_plan" : "team_dashboard.admins_only")}
      </div>
    );

  const isCurrent = data !== undefined && data.from === from && data.to === to;
  const pick = (picked: { from: Date | null; to: Date | null }) => {
    if (!picked.from || !picked.to) return setRange(lastDays(PRESETS[0]));
    const earliest = daysBefore(picked.to, MAX_DAYS - 1);
    setRange({ from: picked.from < earliest ? earliest : picked.from, to: picked.to });
  };

  return (
    <div className="vertical-scrollbar scrollbar-md flex h-full w-full flex-col gap-4 overflow-y-auto p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-body-md-semibold text-primary">{t("team_dashboard.title")}</h1>
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex overflow-hidden rounded-md border border-subtle">
            {PRESETS.map((days) => {
              const preset = lastDays(days);
              const isPicked = dayOf(preset.from) === from && dayOf(preset.to) === to;
              return (
                <button
                  key={days}
                  type="button"
                  aria-pressed={isPicked}
                  className={cn(
                    "px-3 py-1 text-body-xs-regular",
                    isPicked ? "bg-layer-2 text-primary" : "text-tertiary hover:text-secondary"
                  )}
                  onClick={() => setRange(preset)}
                >
                  {t(`team_dashboard.days_${days}`)}
                </button>
              );
            })}
          </div>
          {/* a Persian date label reads right to left even on a left-to-right page */}
          <div dir="auto">
            <DateRangeSelect
              variant="pill-sm"
              className="max-w-none"
              value={range}
              onChange={pick}
              placeholder={t("team_dashboard.range")}
              mergeDates
              weekStartsOn={userProfile?.start_of_the_week}
              calendarSystem={userProfile?.calendar_system}
            />
          </div>
        </div>
      </div>
      {data && (
        // stays mounted while another range loads, so the open teams and the picked view are kept
        <div hidden={!isCurrent}>
          <TeamDashboardView
            data={data.report}
            workspaceSlug={workspaceSlug}
            calendarSystem={userProfile?.calendar_system}
          />
        </div>
      )}
      {!isCurrent &&
        (failure ? (
          <div className="flex flex-col items-start gap-3">
            <div className="text-body-sm-regular text-secondary">{t("team_dashboard.error")}</div>
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label={t("project_dashboard.retry")}
              disabled={isLoading}
              onClick={() => void mutate()}
            />
          </div>
        ) : (
          <div role="status" className="text-body-xs-regular text-tertiary">
            {t("common.loading")}
          </div>
        ))}
    </div>
  );
});
