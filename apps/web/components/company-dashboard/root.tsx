/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import useSWR from "swr";
// plane imports
import { Select } from "@plane/blocks/select";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// components
import { FEATURE_NOT_IN_PLAN_CODE } from "@/components/teams/team-errors";
// local imports
import { CompanyDashboardService } from "./service";
import type { TCompanyDashboardDays, TCompanyWorkspace } from "./service";
import { CompanyDashboardView } from "./view";

const dashboardService = new CompanyDashboardService();

const PERIODS: TCompanyDashboardDays[] = [30, 90];

type TFailure = { status?: number; code?: string };

export const CompanyDashboardRoot = () => {
  const { t } = useTranslation();
  const [days, setDays] = useState<TCompanyDashboardDays>(30);
  // undefined is every workspace the viewer administers
  const [workspace, setWorkspace] = useState<string | undefined>(undefined);

  const { data, error, isLoading, mutate } = useSWR(
    ["companyDashboard", days, workspace ?? ""],
    // the answer remembers what it was asked, to tell it apart from a newer choice
    async () => ({
      days,
      workspace,
      report: await dashboardService.retrieve(workspace ? { days, workspace } : { days }),
    }),
    {
      // keeps the pickers on screen while another choice loads; its figures are hidden below
      keepPreviousData: true,
      // a refusal will not change by asking again
      shouldRetryOnError: (failure: TFailure) => failure.status !== 403,
    }
  );

  const failure = error as TFailure | undefined;
  if (failure?.status === 403)
    return (
      <div className="p-4 text-body-sm-regular text-secondary md:p-6">
        {t(
          failure.code === FEATURE_NOT_IN_PLAN_CODE ? "company_dashboard.not_in_plan" : "company_dashboard.admins_only"
        )}
      </div>
    );

  const isCurrent = data !== undefined && data.days === days && data.workspace === workspace;
  const options: TCompanyWorkspace[] = data
    ? [{ slug: "", name: t("company_dashboard.all_workspaces") }, ...data.report.workspaces]
    : [];
  const selected = options.find((option) => option.slug === (workspace ?? "")) ?? null;

  return (
    <div className="vertical-scrollbar scrollbar-md flex h-full w-full flex-col gap-4 overflow-y-auto p-4 md:p-6">
      {data && (
        <div className="flex flex-wrap items-center justify-end gap-3">
          <Select<TCompanyWorkspace>
            getValues={() => options}
            value={selected}
            onChange={(value) => setWorkspace(value ? String(value) : undefined)}
            getOptionValue={(option) => option.slug}
            getOptionLabel={(option) => option.name}
            showSearch={false}
            pinSelected={false}
          >
            <Select.Trigger variant="select-md" className="w-auto">
              <span>{selected?.name ?? ""}</span>
            </Select.Trigger>
          </Select>
          <div className="flex overflow-hidden rounded-md border border-subtle">
            {PERIODS.map((period) => (
              <button
                key={period}
                type="button"
                aria-pressed={days === period}
                className={cn(
                  "px-3 py-1 text-body-xs-regular",
                  days === period ? "bg-layer-2 text-primary" : "text-tertiary hover:text-secondary"
                )}
                onClick={() => setDays(period)}
              >
                {t(`company_dashboard.days_${period}`)}
              </button>
            ))}
          </div>
        </div>
      )}
      {isCurrent ? (
        <CompanyDashboardView data={data.report} />
      ) : failure ? (
        <div className="flex flex-col items-start gap-3">
          <div className="text-body-sm-regular text-secondary">{t("company_dashboard.error")}</div>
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
      )}
    </div>
  );
};
