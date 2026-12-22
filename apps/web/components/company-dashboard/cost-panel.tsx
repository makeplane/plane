/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
// local imports
import { costTrendRows, formatMoney } from "./capacity";
import { CARD, formatHours } from "./helpers";
import type { TCompanyCost } from "./service";
import { CELL, HEAD_CELL, NAME_CELL } from "./tables";

export const CostPanel = ({ cost }: { cost: TCompanyCost }) => {
  const { t } = useTranslation();
  const weeks = costTrendRows(cost.trend);
  const currencies = cost.currencies.map((total) => total.currency);

  return (
    <div className="flex flex-col gap-4">
      {cost.hidden_projects > 0 && (
        <div className="text-body-xs-regular text-tertiary">
          {t("company_dashboard.cost_hidden", { count: cost.hidden_projects })}
        </div>
      )}
      {cost.projects.length === 0 ? (
        <div className={CARD}>
          <div className="text-body-sm-regular text-secondary">{t("company_dashboard.cost_empty")}</div>
        </div>
      ) : (
        <>
          {/* totals are per currency: amounts in different currencies are never added together */}
          <section className="grid gap-3 md:grid-cols-2">
            {cost.currencies.map((total) => (
              <section key={total.currency} className={CARD} aria-label={total.currency}>
                <h2 className="text-body-sm-semibold text-primary">{total.currency}</h2>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-body-xs-regular">
                  <dt className="text-tertiary">{t("company_dashboard.budget")}</dt>
                  <dd className="text-primary">{formatMoney(total.budget, total.currency)}</dd>
                  <dt className="text-tertiary">{t("company_dashboard.actual")}</dt>
                  <dd className="text-primary">{formatMoney(total.actual, total.currency)}</dd>
                  <dt className="text-tertiary">{t("company_dashboard.unpriced")}</dt>
                  <dd className="text-primary">
                    <span dir="ltr">{formatHours(total.unpriced_seconds)}</span>
                  </dd>
                </dl>
              </section>
            ))}
          </section>

          <section className={CARD}>
            <h2 className="text-body-sm-semibold text-primary">{t("company_dashboard.projects")}</h2>
            <div className="horizontal-scrollbar scrollbar-sm overflow-x-auto">
              <table className="w-full min-w-[36rem] text-body-xs-regular" aria-label={t("company_dashboard.projects")}>
                <thead>
                  <tr className="border-b border-subtle">
                    <th className={HEAD_CELL}>{t("company_dashboard.project")}</th>
                    <th className={HEAD_CELL}>{t("company_dashboard.currency")}</th>
                    <th className={HEAD_CELL}>{t("company_dashboard.budget")}</th>
                    <th className={HEAD_CELL}>{t("company_dashboard.actual")}</th>
                    <th className={HEAD_CELL}>{t("company_dashboard.used")}</th>
                    <th className={HEAD_CELL}>{t("company_dashboard.unpriced")}</th>
                    <th className={HEAD_CELL}>{t("company_dashboard.unvalued")}</th>
                  </tr>
                </thead>
                <tbody>
                  {cost.projects.map((project) => (
                    <tr key={project.id} className="border-b border-subtle last:border-b-0">
                      <th scope="row" className={NAME_CELL} title={project.name}>
                        {project.name}
                      </th>
                      <td className={CELL}>{project.currency}</td>
                      <td className={CELL}>{formatMoney(project.budget, project.currency)}</td>
                      <td className={CELL}>{formatMoney(project.actual, project.currency)}</td>
                      <td className={CELL}>{project.used_percent === null ? "—" : `${project.used_percent}%`}</td>
                      <td className={CELL}>
                        <span dir="ltr">{formatHours(project.unpriced_seconds)}</span>
                      </td>
                      <td className={CELL}>{project.unvalued_items}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className={CARD}>
            <h2 className="text-body-sm-semibold text-primary">{t("company_dashboard.cost_trend")}</h2>
            <div className="horizontal-scrollbar scrollbar-sm overflow-x-auto">
              <table
                className="w-full min-w-[24rem] text-body-xs-regular"
                aria-label={t("company_dashboard.cost_trend")}
              >
                <thead>
                  <tr className="border-b border-subtle">
                    <th className={HEAD_CELL}>{t("company_dashboard.week")}</th>
                    {currencies.map((currency) => (
                      <th key={currency} className={HEAD_CELL}>
                        {currency}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {weeks.map((week) => (
                    <tr key={week.start} className="border-b border-subtle last:border-b-0">
                      <th scope="row" className={NAME_CELL}>
                        <span dir="ltr">
                          {week.start} – {week.end}
                        </span>
                      </th>
                      {currencies.map((currency) => (
                        <td key={currency} className={CELL}>
                          {formatMoney(week.amounts[currency] ?? null, currency)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
};
