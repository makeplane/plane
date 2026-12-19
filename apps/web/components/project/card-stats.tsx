/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { CyclesOutline, MembersOutline, ModuleOutline } from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { useTranslation } from "@plane/i18n";
import type { TProjectAnalyticsCount } from "@plane/types";

type Props = {
  /** `undefined` while the numbers load. */
  stats: TProjectAnalyticsCount | undefined;
  showModules: boolean;
  showCycles: boolean;
};

type TCountProps = {
  icon: React.ReactNode;
  label: string;
  value: string;
};

function Count({ icon, label, value }: TCountProps) {
  return (
    <Tooltip label={label} layout="stacked">
      <span
        aria-label={`${label}: ${value}`}
        className="flex items-center gap-1 text-caption-md-regular text-secondary tabular-nums"
      >
        {icon}
        {value}
      </span>
    </Tooltip>
  );
}

/**
 * The main numbers of a project on its card: how much of its work is done, and how many members,
 * modules and cycles it has. Modules and cycles are left out when the project has turned them off.
 */
export function ProjectCardStats(props: Props) {
  const { stats, showModules, showCycles } = props;
  const { t, currentLocale } = useTranslation();

  if (!stats) {
    return (
      <div className="flex flex-col gap-2.5" aria-hidden>
        <div data-loading className="h-1.5 w-full animate-pulse rounded-full bg-layer-3" />
        <div data-loading className="h-4 w-24 animate-pulse rounded-sm bg-layer-3" />
      </div>
    );
  }

  const format = (value: number) => new Intl.NumberFormat(currentLocale).format(value);
  const total = stats.total_issues ?? 0;
  const done = stats.completed_issues ?? 0;
  const percent = total > 0 ? Math.round((done / total) * 100) : 0;

  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center justify-between gap-2 text-caption-md-regular text-tertiary">
          <span className="truncate">{t("sidebar.work_items")}</span>
          <span className="tabular-nums" dir="ltr">
            {format(done)}/{format(total)}
          </span>
        </div>
        <div
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          aria-label={t("home.project_report.work_items_done", { done, total })}
          className="h-1.5 w-full overflow-hidden rounded-full bg-layer-3"
        >
          <div className="h-full rounded-full bg-success-primary" style={{ width: `${percent}%` }} />
        </div>
      </div>
      <div className="flex items-center gap-4">
        <Count
          icon={<MembersOutline className="size-3.5 text-icon-tertiary" />}
          label={t("members")}
          value={format(stats.total_members ?? 0)}
        />
        {showModules && (
          <Count
            icon={<ModuleOutline className="size-3.5 text-icon-tertiary" />}
            label={t("sidebar.modules")}
            value={format(stats.total_modules ?? 0)}
          />
        )}
        {showCycles && (
          <Count
            icon={<CyclesOutline className="size-3.5 text-icon-tertiary" />}
            label={t("sidebar.cycles")}
            value={format(stats.total_cycles ?? 0)}
          />
        )}
      </div>
    </div>
  );
}
