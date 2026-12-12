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

type TMemberSortKey = "member" | "delivered" | "on_time" | "overdue" | "logged_time" | "accuracy";

const MEMBER_VALUES: Record<TMemberSortKey, (row: TCompanyMemberRow) => number | string | null> = {
  member: (row) => row.display_name.toLowerCase(),
  delivered: (row) => row.delivered,
  on_time: (row) => percentOf(row.on_time, row.with_due_date),
  overdue: (row) => row.overdue,
  logged_time: (row) => row.logged_seconds,
  accuracy: (row) => percentOf(row.accuracy.accurate, row.accuracy.measured),
};

export const MembersTable = ({ data }: { data: TCompanyDashboard }) => {
  const { t } = useTranslation();
  // null keeps the server's order, by name, so the page does not open as a ranking
  const [sort, setSort] = useState<{ key: TMemberSortKey; direction: TSortDirection } | null>(null);
  const rows = sort ? sortRows(data.members, MEMBER_VALUES[sort.key], sort.direction) : data.members;
  const columns: TMemberSortKey[] = [
    "member",
    "delivered",
    "on_time",
    "overdue",
    ...(data.columns.logged_time ? (["logged_time"] as const) : []),
    ...(data.columns.accuracy ? (["accuracy"] as const) : []),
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
            {columns.map((key) => (
              <th
                key={key}
                className={HEAD_CELL}
                aria-sort={sort?.key === key ? (sort.direction === "asc" ? "ascending" : "descending") : undefined}
              >
                <button type="button" className="flex items-center gap-1 hover:text-primary" onClick={() => pick(key)}>
                  {t(`company_dashboard.${key}`)}
                  {sort?.key === key && <span aria-hidden="true">{sort.direction === "asc" ? "↑" : "↓"}</span>}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((member) => (
            <tr key={member.id} className="border-b border-subtle last:border-b-0">
              <th scope="row" className={NAME_CELL} title={member.display_name}>
                {member.display_name}
              </th>
              <td className={CELL}>{member.delivered}</td>
              <td className={CELL}>
                <Share part={member.on_time} total={member.with_due_date} />
              </td>
              <td className={CELL}>{member.overdue}</td>
              {data.columns.logged_time && (
                <td className={CELL}>
                  {member.logged_seconds === null ? "—" : <span dir="ltr">{formatHours(member.logged_seconds)}</span>}
                </td>
              )}
              {data.columns.accuracy && (
                <td className={CELL}>
                  <Share part={member.accuracy.accurate} total={member.accuracy.measured} />
                  {member.accuracy.measured > 0 && (
                    <span className="ms-1 text-tertiary">
                      ({t("company_dashboard.over_under", { over: member.accuracy.over, under: member.accuracy.under })}
                      )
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
