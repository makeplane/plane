/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
// plane imports
import { useTranslation } from "@plane/i18n";
// local imports
import { dayLabel } from "./helpers";
import type { TCompanyDashboard, TModuleVerdict } from "./service";
import { CELL, HEAD_CELL, NAME_CELL } from "./tables";

const REASONS: Record<TModuleVerdict, string> = {
  late: "company_dashboard.risk_late",
  over_pace: "company_dashboard.risk_over_pace",
  nothing_delivered: "company_dashboard.risk_nothing",
};

/** The modules that are late or will not make their due date, worst first. */
export const ModulesAtRisk = ({ modules }: { modules: TCompanyDashboard["modules"] }) => {
  const { t } = useTranslation();
  const { items, total, dated, undated } = modules;

  return (
    <div className="flex flex-col gap-2">
      {items.length === 0 ? (
        <div className="text-body-sm-regular text-tertiary">
          {/* an empty list means nothing only when there was something to judge */}
          {t(dated > 0 ? "company_dashboard.risk_none" : "company_dashboard.risk_no_dates")}
        </div>
      ) : (
        <div className="horizontal-scrollbar scrollbar-sm overflow-x-auto">
          <table className="w-full min-w-[32rem] text-body-xs-regular" aria-label={t("company_dashboard.risk_title")}>
            <thead>
              <tr className="border-b border-subtle">
                <th className={HEAD_CELL}>{t("company_dashboard.risk_module")}</th>
                <th className={HEAD_CELL}>{t("company_dashboard.project")}</th>
                <th className={HEAD_CELL}>{t("company_dashboard.risk_due")}</th>
                <th className={HEAD_CELL}>{t("company_dashboard.open")}</th>
                <th className={HEAD_CELL}>{t("company_dashboard.risk_why")}</th>
              </tr>
            </thead>
            <tbody>
              {items.map((module) => (
                <tr key={module.id} className="border-b border-subtle last:border-b-0">
                  <th scope="row" className={NAME_CELL} title={module.name}>
                    {module.is_member ? (
                      <Link
                        className="hover:underline"
                        href={`/${module.workspace_slug}/projects/${module.project_id}/modules/${module.id}/`}
                      >
                        {module.name}
                      </Link>
                    ) : (
                      module.name
                    )}
                  </th>
                  <td className={CELL}>{module.project_name}</td>
                  <td className={CELL}>{dayLabel(module.target_date)}</td>
                  <td className={CELL}>{module.open}</td>
                  <td className={CELL}>{t(REASONS[module.verdict], { days: module.days })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {total > items.length && (
        <p className="text-body-xs-regular text-tertiary">
          {t("company_dashboard.risk_more", { shown: items.length, total })}
        </p>
      )}
      {undated > 0 && (
        <p className="text-body-xs-regular text-tertiary">{t("company_dashboard.risk_undated", { count: undated })}</p>
      )}
    </div>
  );
};
