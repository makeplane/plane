/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import type { ReactNode } from "react";
import { Tab, Tabs, TabsList, TabsPanel } from "@makeplane/propel/components/tabs";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { StatWidget } from "@/components/home/home-project-report-charts";
// local imports
import { CostPanel } from "./cost-panel";
import { CARD } from "./helpers";
import { FlowChart } from "./flow-chart";
import { OverdueAge, PlanningHealth } from "./health";
import { ModulesAtRisk } from "./modules-at-risk";
import type { TCompanyDashboard } from "./service";
import { MembersTable, ProjectsTable } from "./tables";

type TCompanyTab = "tasks" | "cost" | "people";

/** A card that shows the present moment, whatever period is picked. */
const NowCard = ({ title, children }: { title: string; children: ReactNode }) => {
  const { t } = useTranslation();
  return (
    <section className={CARD} aria-label={title}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-body-sm-semibold text-primary">{title}</h2>
        <span className="text-body-xs-regular text-tertiary">{t("company_dashboard.as_of_now")}</span>
      </div>
      {children}
    </section>
  );
};

export const CompanyDashboardView = ({ data }: { data: TCompanyDashboard }) => {
  const { t } = useTranslation();
  const [chosen, setChosen] = useState<TCompanyTab>("tasks");
  // the cost tab goes when the plan has no cost, so a choice of it falls back to the first tab
  const tab: TCompanyTab = chosen === "cost" && data.cost === null ? "tasks" : chosen;

  return (
    <div className="flex flex-col gap-4">
      {data.excluded_workspaces.length > 0 && (
        <div className="text-body-xs-regular text-tertiary">
          {t("company_dashboard.excluded", {
            names: data.excluded_workspaces.map((workspace) => workspace.name).join(", "),
          })}
        </div>
      )}
      <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatWidget label={t("company_dashboard.projects")} value={String(data.summary.projects)} tone="info" />
        <StatWidget label={t("company_dashboard.open")} value={String(data.summary.open)} tone="warning" />
        <StatWidget label={t("company_dashboard.delivered")} value={String(data.summary.delivered)} tone="success" />
        <StatWidget
          label={t("company_dashboard.overdue")}
          value={String(data.summary.overdue)}
          tone={data.summary.overdue > 0 ? "danger" : "success"}
        />
      </section>

      <Tabs variant="underline" value={tab} onValueChange={(value) => setChosen(value as TCompanyTab)}>
        <TabsList aria-label={t("company_dashboard.tabs_label")}>
          <Tab value="tasks" label={t("company_dashboard.tab_tasks")} />
          {data.cost !== null && <Tab value="cost" label={t("company_dashboard.tab_cost")} />}
          <Tab value="people" label={t("company_dashboard.tab_people")} />
        </TabsList>

        <TabsPanel value="tasks">
          <div className="flex flex-col gap-4">
            <section className={CARD}>
              <h2 className="text-body-sm-semibold text-primary">{t("company_dashboard.flow_title")}</h2>
              <FlowChart trend={data.trend} />
            </section>
            <NowCard title={t("company_dashboard.risk_title")}>
              <ModulesAtRisk modules={data.modules} />
            </NowCard>
            <div className="grid gap-4 md:grid-cols-2">
              <NowCard title={t("company_dashboard.age_title")}>
                <OverdueAge age={data.overdue_age} />
              </NowCard>
              <NowCard title={t("company_dashboard.planning_title")}>
                <PlanningHealth planning={data.planning} />
              </NowCard>
            </div>
            <section className={CARD}>
              <h2 className="text-body-sm-semibold text-primary">{t("company_dashboard.projects")}</h2>
              {data.projects.length === 0 ? (
                <div className="text-body-sm-regular text-tertiary">{t("company_dashboard.no_projects")}</div>
              ) : (
                <ProjectsTable data={data} />
              )}
            </section>
          </div>
        </TabsPanel>

        {data.cost !== null && (
          <TabsPanel value="cost">
            <CostPanel cost={data.cost} />
          </TabsPanel>
        )}

        <TabsPanel value="people">
          <section className={CARD}>
            <h2 className="text-body-sm-semibold text-primary">{t("company_dashboard.members")}</h2>
            <MembersTable data={data} />
            <p className="text-body-xs-regular text-tertiary">{t("company_dashboard.footnote")}</p>
          </section>
        </TabsPanel>
      </Tabs>
    </div>
  );
};
