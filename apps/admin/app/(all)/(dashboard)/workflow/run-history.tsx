/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import type { TWorkflowRule, TWorkflowRun } from "@plane/types";

import { BillingEmptyState, BillingSection } from "../billing/components/billing-layout";
import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";
import { WORKFLOW_RUNS_KEY, workflowRuleService } from "./shared";

const STATUS_VARIANT = { success: "success", failed: "danger", skipped: "neutral", pending: "warning" } as const;

const CELL_CLASS = "px-2 py-2 text-start align-top text-body-xs-regular";

type TProps = { rule: TWorkflowRule | null; onShowAll: () => void };

export function RunHistory({ rule, onShowAll }: TProps) {
  const { t, formatDateTime } = useBillingFormat();
  const { data, error, mutate, isValidating } = useSWR([WORKFLOW_RUNS_KEY, rule?.id ?? ""], () =>
    workflowRuleService.runs(rule?.id)
  );
  const runs: TWorkflowRun[] = data ?? [];

  return (
    <BillingSection title={rule ? t("rules.runs.of", { name: rule.name }) : t("rules.runs.title")}>
      <div className="flex gap-2">
        <Button
          variant="secondary"
          stretch="auto"
          size="sm"
          label={t("rules.runs.refresh")}
          loading={isValidating}
          onClick={() => mutate()}
        />
        {rule && <Button variant="ghost" stretch="auto" size="sm" label={t("rules.runs.all")} onClick={onShowAll} />}
      </div>
      {error ? (
        <BillingEmptyState message={getErrorMessage(error, t("rules.runs.load_failed"))} />
      ) : runs.length === 0 ? (
        <BillingEmptyState message={t("rules.runs.empty")} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-subtle text-tertiary">
              <tr>
                <th className={CELL_CLASS}>{t("rules.runs.time")}</th>
                <th className={CELL_CLASS}>{t("rules.runs.rule")}</th>
                <th className={CELL_CLASS}>{t("rules.runs.workspace")}</th>
                <th className={CELL_CLASS}>{t("rules.runs.item")}</th>
                <th className={CELL_CLASS}>{t("rules.runs.result")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-subtle text-primary">
              {runs.map((run) => (
                <tr key={run.id}>
                  <td className={CELL_CLASS}>{formatDateTime(run.created_at)}</td>
                  <td className={CELL_CLASS}>{run.rule_name}</td>
                  <td className={CELL_CLASS}>{run.workspace_slug}</td>
                  <td className={CELL_CLASS}>
                    <span className="font-mono">{run.issue_identifier}</span> {run.issue_name}
                  </td>
                  <td className={CELL_CLASS}>
                    <div className="flex flex-col items-start gap-1">
                      <Badge size="xs" variant={STATUS_VARIANT[run.status]} label={t(`rules.runs.${run.status}`)} />
                      <span className="text-tertiary">{run.detail}</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </BillingSection>
  );
}
