/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Fragment, useState } from "react";
import Link from "next/link";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { TUserProfile } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { sortRows } from "@/components/company-dashboard/helpers";
import type { TSortDirection } from "@/components/company-dashboard/helpers";
import { CELL, HEAD_CELL, NAME_CELL } from "@/components/company-dashboard/tables";
// local imports
import { TeamDashboardCharts } from "./charts";
import { columnsFor, TABS } from "./columns";
import type { TColumn, TRow, TTab } from "./columns";
import type { TTeamDashboard } from "./service";

type TSort = { key: string; direction: TSortDirection };

type Props = { data: TTeamDashboard; workspaceSlug: string; calendarSystem?: TUserProfile["calendar_system"] };

const teamRow = (team: TTeamDashboard["teams"][number]): TRow => ({
  figures: team.figures,
  memberCount: team.member_ids.length,
});
const memberRow = (member: TTeamDashboard["members"][number]): TRow => ({ figures: member.figures, memberCount: null });

export const TeamDashboardView = ({ data, workspaceSlug, calendarSystem }: Props) => {
  const { t } = useTranslation();
  const [tab, setTab] = useState<TTab>("tasks");
  // null keeps the server's order, by name, so the page does not open as a ranking
  const [sort, setSort] = useState<TSort | null>(null);
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set());

  if (data.teams.length === 0)
    return (
      <div className="flex flex-col items-start gap-2 text-body-sm-regular text-secondary">
        {t("team_dashboard.no_teams")}
        <Link href={`/${workspaceSlug}/teams/teams/`} className="text-accent-primary hover:underline">
          {t("team_dashboard.create_team")}
        </Link>
      </div>
    );

  const state = tab === "tasks" ? "ok" : data.views[tab];
  const columns = columnsFor(tab, data, t);
  const sorted = columns.find((column) => column.key === sort?.key);
  const ordered = <T,>(rows: T[], toRow: (row: T) => TRow): T[] =>
    sort && sorted?.value ? sortRows(rows, (row) => sorted.value?.(toRow(row)) ?? null, sort.direction) : rows;

  const pickSort = (key: string) =>
    setSort((current) => ({ key, direction: current?.key === key && current.direction === "desc" ? "asc" : "desc" }));
  const toggle = (teamId: string) =>
    setOpened((current) => {
      const next = new Set(current);
      if (!next.delete(teamId)) next.add(teamId);
      return next;
    });

  const cells = (row: TRow, cellColumns: TColumn[]) =>
    cellColumns.map((column) => (
      <td key={column.key} className={cn(CELL, "align-top")}>
        {column.render(row)}
      </td>
    ));

  return (
    <div className="flex flex-col gap-3">
      <TeamDashboardCharts data={data} calendarSystem={calendarSystem} />
      <div className="flex flex-wrap gap-1 border-b border-subtle">
        {TABS.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={tab === key}
            className={cn(
              "-mb-px border-b-2 px-3 py-1.5 text-body-sm-medium",
              tab === key
                ? "border-accent-strong text-primary"
                : "border-transparent text-tertiary hover:text-secondary"
            )}
            onClick={() => {
              setTab(key);
              setSort(null);
            }}
          >
            {t(`team_dashboard.tab_${key}`)}
          </button>
        ))}
      </div>
      {state !== "ok" ? (
        <div className="text-body-sm-regular text-tertiary">{t(`team_dashboard.${state}`)}</div>
      ) : (
        <div className="horizontal-scrollbar scrollbar-sm overflow-x-auto">
          <table className="w-full min-w-[32rem] text-body-xs-regular" aria-label={t("team_dashboard.title")}>
            <thead>
              <tr className="border-b border-subtle">
                <th className={HEAD_CELL}>{t("team_dashboard.team")}</th>
                {columns.map((column) => (
                  <th
                    key={column.key}
                    className={HEAD_CELL}
                    aria-sort={
                      sort?.key === column.key ? (sort.direction === "asc" ? "ascending" : "descending") : undefined
                    }
                  >
                    {column.value ? (
                      <button
                        type="button"
                        className="flex items-center gap-1 hover:text-primary"
                        onClick={() => pickSort(column.key)}
                      >
                        {column.label}
                        {sort?.key === column.key && (
                          <span aria-hidden="true">{sort.direction === "asc" ? "↑" : "↓"}</span>
                        )}
                      </button>
                    ) : (
                      column.label
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ordered(data.teams, teamRow).map((team) => {
                const isOpen = opened.has(team.id);
                const members = data.members.filter((member) => team.member_ids.includes(member.id));
                return (
                  <Fragment key={team.id}>
                    <tr className="border-b border-subtle">
                      <th scope="row" className={cn(NAME_CELL, "align-top font-medium")} title={team.name}>
                        <button
                          type="button"
                          aria-expanded={isOpen}
                          className="flex max-w-full items-center gap-1.5 hover:underline"
                          onClick={() => toggle(team.id)}
                        >
                          <span aria-hidden="true" className="text-tertiary rtl:-scale-x-100">
                            {isOpen ? "▾" : "▸"}
                          </span>
                          <span className="truncate">{team.name}</span>
                        </button>
                      </th>
                      {cells(teamRow(team), columns)}
                    </tr>
                    {isOpen && members.length === 0 && (
                      <tr className="border-b border-subtle bg-layer-1">
                        <td colSpan={columns.length + 1} className={cn(CELL, "ps-7 text-tertiary")}>
                          {t("team_dashboard.no_members")}
                        </td>
                      </tr>
                    )}
                    {isOpen &&
                      ordered(members, memberRow).map((member) => (
                        <tr key={member.id} className="border-b border-subtle bg-layer-1">
                          <th scope="row" className={cn(NAME_CELL, "ps-7 align-top")} title={member.display_name}>
                            {/* a row header is bold by default; members read lighter than their team */}
                            <span className="text-body-xs-regular">{member.display_name}</span>
                          </th>
                          {cells(memberRow(member), columns)}
                        </tr>
                      ))}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-body-xs-regular text-tertiary">{t("team_dashboard.footnote")}</p>
    </div>
  );
};
