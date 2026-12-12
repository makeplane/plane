/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
// local imports
import { percentOf } from "./helpers";
import type { TCompanyDashboard } from "./service";

const ROW = "flex items-center justify-between gap-3 border-b border-subtle py-1.5 last:border-b-0";

/** How long the overdue work has been overdue. */
export const OverdueAge = ({ age }: { age: TCompanyDashboard["overdue_age"] }) => {
  const { t } = useTranslation();

  return (
    <ul className="text-body-xs-regular">
      {(["week", "month", "older"] as const).map((bucket) => (
        <li key={bucket} className={ROW}>
          <span className="text-secondary">{t(`company_dashboard.age_${bucket}`)}</span>
          <span className="font-medium text-primary">{age[bucket]}</span>
        </li>
      ))}
    </ul>
  );
};

/** What the open work lacks, which says how far the other figures can be trusted. */
export const PlanningHealth = ({ planning }: { planning: TCompanyDashboard["planning"] }) => {
  const { t } = useTranslation();
  const gaps = [
    { key: "planning_assignee", part: planning.without_assignee, total: planning.open },
    { key: "planning_due", part: planning.without_due_date, total: planning.open },
    { key: "planning_estimate", part: planning.without_estimate, total: planning.estimable },
  ];

  return (
    <ul className="text-body-xs-regular">
      {gaps.map(({ key, part, total }) => {
        const percent = percentOf(part, total);
        return (
          <li key={key} className={ROW}>
            <span className="text-secondary">{t(`company_dashboard.${key}`)}</span>
            <span className="font-medium text-primary">
              {percent === null ? "—" : t("company_dashboard.planning_share", { percent, part, total })}
            </span>
          </li>
        );
      })}
    </ul>
  );
};
