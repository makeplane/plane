/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// components
import { formatHours, percentOf } from "@/components/company-dashboard/helpers";
// local imports
import type { TComparison, TTeamDashboard, TTeamFigures } from "./service";

export type TTab = "tasks" | "points" | "time" | "cost" | "categories";

export const TABS: TTab[] = ["tasks", "points", "time", "cost", "categories"];

/** A team row, or one of its members; only a team has a head count. */
export type TRow = { figures: TTeamFigures; memberCount: number | null };

export type TColumn = {
  key: string;
  label: string;
  /** what the column sorts by; left out where figures cannot be ordered, as money in several currencies */
  value?: (row: TRow) => number | null;
  render: (row: TRow) => ReactNode;
};

type TTranslate = (key: string, params?: Record<string, unknown>) => string;

const NUMBER = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });

const Figure = ({ children }: { children: ReactNode }) => <span dir="ltr">{children}</span>;

const difference = ({ estimated, spent }: TComparison): string => {
  const gap = Math.round((spent - estimated) * 100) / 100;
  return `${gap > 0 ? "+" : ""}${NUMBER.format(gap)}`;
};

/** Estimated, spent, their difference and what they were measured over. Nothing measured is a dash, not zero. */
const comparisonColumns = (t: TTranslate, view: "points" | "time"): TColumn[] => {
  const of = (key: string, text: (found: TComparison) => string, sort: (found: TComparison) => number): TColumn => ({
    key,
    label: t(`team_dashboard.${key}`),
    value: ({ figures }) => (figures[view].measured ? sort(figures[view]) : null),
    render: ({ figures }) => (figures[view].measured ? <Figure>{text(figures[view])}</Figure> : "—"),
  });
  return [
    of(
      "estimated",
      (found) => NUMBER.format(found.estimated),
      (found) => found.estimated
    ),
    of(
      "spent",
      (found) => NUMBER.format(found.spent),
      (found) => found.spent
    ),
    of("difference", difference, (found) => found.spent - found.estimated),
    {
      key: "measured",
      label: t("team_dashboard.measured"),
      value: ({ figures }) => figures[view].measured,
      render: ({ figures }) =>
        t("team_dashboard.measured_of", { measured: figures[view].measured, total: figures.delivered }),
    },
  ];
};

/** One line per currency: amounts in different currencies are never added together. */
const costColumns = (t: TTranslate): TColumn[] => {
  const of = (key: string, line: (found: TTeamFigures["cost"][number], row: TRow) => ReactNode): TColumn => ({
    key,
    label: t(`team_dashboard.${key}`),
    render: (row) =>
      row.figures.cost.length === 0
        ? "—"
        : row.figures.cost.map((found) => (
            <span key={found.currency} className="block">
              {line(found, row)}
            </span>
          )),
  });
  // the names cost estimates use
  const name = (currency: string) => t(`project_settings.estimates.currencies.${currency}`);
  return [
    of("estimated", (found) => <Figure>{`${NUMBER.format(found.estimated)} ${name(found.currency)}`}</Figure>),
    of("spent", (found) => <Figure>{`${NUMBER.format(found.spent)} ${name(found.currency)}`}</Figure>),
    of("difference", (found) => <Figure>{`${difference(found)} ${name(found.currency)}`}</Figure>),
    of("measured", (found, row) =>
      t("team_dashboard.measured_of", { measured: found.measured, total: row.figures.delivered })
    ),
  ];
};

/** A plain number, sortable by itself; a dash where there is none. */
const countColumn = (key: string, label: string, value: (row: TRow) => number | null): TColumn => ({
  key,
  label,
  value,
  render: (row) => value(row) ?? "—",
});

export const columnsFor = (tab: TTab, data: TTeamDashboard, t: TTranslate): TColumn[] => {
  const count = (key: string, value: (row: TRow) => number | null) =>
    countColumn(key, t(`team_dashboard.${key}`), value);
  const delivered = count("delivered", ({ figures }) => figures.delivered);

  if (tab === "points" || tab === "time") return comparisonColumns(t, tab);
  if (tab === "cost") return costColumns(t);
  if (tab === "categories")
    return [
      delivered,
      ...data.category_values.map((name) =>
        countColumn(`category:${name}`, name, ({ figures }) => figures.categories[name] ?? 0)
      ),
    ];
  return [
    count("members", ({ memberCount }) => memberCount),
    delivered,
    {
      key: "on_time",
      label: t("team_dashboard.on_time"),
      value: ({ figures }) => percentOf(figures.on_time, figures.with_due_date),
      render: ({ figures }) => {
        const percent = percentOf(figures.on_time, figures.with_due_date);
        return percent === null ? "—" : t("team_dashboard.percent_of", { percent, total: figures.with_due_date });
      },
    },
    count("overdue", ({ figures }) => figures.overdue),
    ...(data.logged_time
      ? [
          {
            key: "logged_time",
            label: t("team_dashboard.logged_time"),
            value: ({ figures }: TRow) => figures.logged_seconds,
            render: ({ figures }: TRow) =>
              figures.logged_seconds === null ? "—" : <Figure>{formatHours(figures.logged_seconds)}</Figure>,
          },
        ]
      : []),
  ];
};
