/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import Link from "next/link";
// plane imports
import { useTranslation } from "@plane/i18n";
// local imports
import { formatMoney, loadBand } from "./capacity";
import type { TLoadBand } from "./capacity";
import { formatHours, percentOf, sortRows } from "./helpers";
import type { TSortDirection } from "./helpers";
import type { TCompanyDashboard, TCompanyMemberRow } from "./service";

export const HEAD_CELL = "px-2 py-1.5 text-start font-medium whitespace-nowrap text-tertiary";
export const CELL = "px-2 py-1.5 whitespace-nowrap text-secondary";
// narrow screens keep room for the figures beside the name
export const NAME_CELL = "max-w-32 truncate md:max-w-56 px-2 py-1.5 text-start font-normal text-primary";

/** A share with what it was taken from, or a dash for a share of nothing. */
const Share = ({ part, total }: { part: number; total: number }) => {
  const { t } = useTranslation();
  const percent = percentOf(part, total);
  return <span>{percent === null ? "—" : t("company_dashboard.percent_of", { percent, total })}</span>;
};

/** The colour of a share of capacity: idle is quiet, a strain is a warning, an overload is red. */
const LOAD_CLASS: Record<TLoadBand, string> = {
  low: "text-tertiary",
  ok: "text-success-primary",
  high: "text-warning-primary",
  over: "text-danger-primary",
};

export const ProjectsTable = ({ data }: { data: TCompanyDashboard }) => {
  const { t } = useTranslation();
  const workspaceNames = new Map(data.workspaces.map((workspace) => [workspace.slug, workspace.name]));

  return (
    <div className="horizontal-scrollbar scrollbar-sm overflow-x-auto">
      <table className="w-full min-w-[36rem] text-body-xs-regular" aria-label={t("company_dashboard.projects")}>
        <thead>
          <tr className="border-b border-subtle">
            <th className={HEAD_CELL}>{t("company_dashboard.project")}</th>
            <th className={HEAD_CELL}>{t("company_dashboard.workspace")}</th>
            <th className={HEAD_CELL}>{t("company_dashboard.progress")}</th>
            <th className={HEAD_CELL}>{t("company_dashboard.open")}</th>
            <th className={HEAD_CELL}>{t("company_dashboard.overdue")}</th>
            <th className={HEAD_CELL}>{t("company_dashboard.delivered")}</th>
            {data.columns.accuracy && <th className={HEAD_CELL}>{t("company_dashboard.accuracy")}</th>}
          </tr>
        </thead>
        <tbody>
          {data.projects.map((project) => (
            <tr key={project.id} className="border-b border-subtle last:border-b-0">
              <th scope="row" className={NAME_CELL} title={project.name}>
                {project.is_member ? (
                  <Link
                    href={`/${project.workspace_slug}/projects/${project.id}/dashboard/`}
                    className="hover:underline"
                  >
                    {project.name}
                  </Link>
                ) : (
                  project.name
                )}
              </th>
              <td className={CELL}>{workspaceNames.get(project.workspace_slug) ?? project.workspace_slug}</td>
              <td className={CELL}>
                <span className="flex items-center gap-2">
                  <span className="h-1.5 w-16 overflow-hidden rounded-full bg-layer-2">
                    <span
                      className="block h-full rounded-full bg-accent-primary"
                      style={{ width: `${project.progress}%` }}
                    />
                  </span>
                  {project.progress}%
                </span>
              </td>
              <td className={CELL}>{project.open}</td>
              <td className={CELL}>{project.overdue}</td>
              <td className={CELL}>{project.delivered}</td>
              {data.columns.accuracy && (
                <td className={CELL}>
                  {project.accuracy?.accurate_percent == null ? (
                    "—"
                  ) : (
                    <span>
                      {t("company_dashboard.percent_of", {
                        percent: project.accuracy.accurate_percent,
                        total: project.accuracy.measured,
                      })}
                    </span>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

type TMemberSortKey =
  | "member"
  | "delivered"
  | "on_time"
  | "overdue"
  | "open"
  | "allocated"
  | "logged_time"
  | "utilization"
  | "accuracy";

/** A column of the members table: the sortable ones, and the cost, which is shown but not ranked. */
type TMemberColumn = TMemberSortKey | "cost";

const MEMBER_VALUES: Record<TMemberSortKey, (row: TCompanyMemberRow) => number | string | null> = {
  member: (row) => row.display_name.toLowerCase(),
  delivered: (row) => row.delivered,
  on_time: (row) => percentOf(row.on_time, row.with_due_date),
  overdue: (row) => row.overdue,
  open: (row) => row.open,
  allocated: (row) => row.allocated_percent,
  logged_time: (row) => row.logged_seconds,
  utilization: (row) => row.utilization_percent,
  accuracy: (row) => percentOf(row.accuracy.accurate, row.accuracy.measured),
};

const costText = (member: TCompanyMemberRow): string => {
  if (!member.cost || member.cost.length === 0) return "—";
  return member.cost.map((amount) => formatMoney(amount.amount, amount.currency)).join(" · ");
};

export const MembersTable = ({ data }: { data: TCompanyDashboard }) => {
  const { t } = useTranslation();
  // null keeps the server's order, by name, so the page does not open as a ranking
  const [sort, setSort] = useState<{ key: TMemberSortKey; direction: TSortDirection } | null>(null);
  const rows = sort ? sortRows(data.members, MEMBER_VALUES[sort.key], sort.direction) : data.members;
  const { columns: shown } = data;
  // the order of the columns is the order of the cells below
  const columns: TMemberColumn[] = [
    "member",
    "delivered",
    "on_time",
    "overdue",
    "open",
    ...(shown.capacity ? (["allocated"] as const) : []),
    ...(shown.logged_time ? (["logged_time"] as const) : []),
    ...(shown.capacity ? (["utilization"] as const) : []),
    ...(shown.cost ? (["cost"] as const) : []),
    ...(shown.accuracy ? (["accuracy"] as const) : []),
  ];

  const pick = (key: TMemberSortKey) =>
    setSort((current) => {
      if (current?.key === key) return { key, direction: current.direction === "asc" ? "desc" : "asc" };
      // names read from A, figures from the largest
      return { key, direction: key === "member" ? "asc" : "desc" };
    });

  return (
    <div className="horizontal-scrollbar scrollbar-sm overflow-x-auto">
      <table className="w-full min-w-[36rem] text-body-xs-regular" aria-label={t("company_dashboard.members")}>
        <thead>
          <tr className="border-b border-subtle">
            {columns.map((key) =>
              key === "cost" ? (
                <th key={key} className={HEAD_CELL}>
                  {t("company_dashboard.cost")}
                </th>
              ) : (
                <th
                  key={key}
                  className={HEAD_CELL}
                  aria-sort={sort?.key === key ? (sort.direction === "asc" ? "ascending" : "descending") : undefined}
                >
                  <button
                    type="button"
                    className="flex items-center gap-1 hover:text-primary"
                    onClick={() => pick(key)}
                  >
                    {t(`company_dashboard.${key}`)}
                    {sort?.key === key && <span aria-hidden="true">{sort.direction === "asc" ? "↑" : "↓"}</span>}
                  </button>
                </th>
              )
            )}
          </tr>
        </thead>
        <tbody>
          {rows.map((member) => {
            const band = loadBand(member.utilization_percent);
            return (
              <tr key={member.id} className="border-b border-subtle last:border-b-0">
                <th scope="row" className={NAME_CELL} title={member.display_name}>
                  {member.display_name}
                </th>
                <td className={CELL}>{member.delivered}</td>
                <td className={CELL}>
                  <Share part={member.on_time} total={member.with_due_date} />
                </td>
                <td className={CELL}>{member.overdue}</td>
                <td className={CELL}>{member.open}</td>
                {shown.capacity && (
                  <td className={CELL}>
                    {member.allocated_percent === null ? (
                      t("company_dashboard.not_set")
                    ) : (
                      <span dir="ltr">
                        {member.allocated_percent}%{member.capacity_hours !== null && ` · ${member.capacity_hours}h`}
                      </span>
                    )}
                  </td>
                )}
                {shown.logged_time && (
                  <td className={CELL}>
                    {member.logged_seconds === null ? "—" : <span dir="ltr">{formatHours(member.logged_seconds)}</span>}
                  </td>
                )}
                {shown.capacity && (
                  <td className={CELL}>
                    {member.utilization_percent === null || band === null ? (
                      "—"
                    ) : (
                      <span className={LOAD_CLASS[band]} title={t(`company_dashboard.load_${band}`)}>
                        <span dir="ltr">{member.utilization_percent}%</span>
                      </span>
                    )}
                  </td>
                )}
                {shown.cost && <td className={CELL}>{costText(member)}</td>}
                {shown.accuracy && (
                  <td className={CELL}>
                    <Share part={member.accuracy.accurate} total={member.accuracy.measured} />
                    {member.accuracy.measured > 0 && (
                      <span className="ms-1 text-tertiary">
                        (
                        {t("company_dashboard.over_under", {
                          over: member.accuracy.over,
                          under: member.accuracy.under,
                        })}
                        )
                      </span>
                    )}
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
