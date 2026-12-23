/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import type { TWorkflowRule } from "@plane/types";

import { BillingEmptyState, BillingRTLFrame, BillingSection } from "../billing/components/billing-layout";
import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";
import { DefaultsSection } from "./defaults-section";
import { RenewalRuleCard } from "./renewal-rule-card";
import { RuleForm } from "./rule-form";
import { RuleList } from "./rule-list";
import { RunHistory } from "./run-history";
import { WORKFLOW_RULES_KEY, workflowRuleService } from "./shared";

export default function WorkflowPage() {
  const { t } = useBillingFormat();
  const { data, error, isLoading, mutate } = useSWR(WORKFLOW_RULES_KEY, () => workflowRuleService.list());
  const [editing, setEditing] = useState<TWorkflowRule | "new" | null>(null);
  const [historyOf, setHistoryOf] = useState<TWorkflowRule | null>(null);
  const rules: TWorkflowRule[] = data ?? [];

  return (
    <BillingRTLFrame title={t("workflow.title")} description={t("rules.page_description")}>
      {editing ? (
        <RuleForm
          key={editing === "new" ? "new" : editing.id}
          rule={editing === "new" ? undefined : editing}
          onCancel={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            mutate();
          }}
        />
      ) : (
        <div>
          <Button variant="primary" stretch="auto" size="lg" label={t("rules.new")} onClick={() => setEditing("new")} />
        </div>
      )}

      <BillingSection title={t("rules.section")}>
        {error ? (
          <BillingEmptyState message={getErrorMessage(error, t("rules.load_failed"))} />
        ) : isLoading ? (
          <BillingEmptyState message={t("rules.loading")} />
        ) : rules.length === 0 ? (
          <BillingEmptyState message={t("rules.empty")} />
        ) : (
          <RuleList rules={rules} onChanged={() => mutate()} onEdit={setEditing} onHistory={setHistoryOf} />
        )}
      </BillingSection>

      <RenewalRuleCard />
      <RunHistory rule={historyOf} onShowAll={() => setHistoryOf(null)} />
      <DefaultsSection />
    </BillingRTLFrame>
  );
}
