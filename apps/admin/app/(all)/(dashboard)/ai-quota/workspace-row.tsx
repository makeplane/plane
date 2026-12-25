/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Badge } from "@makeplane/propel/components/badge";
import type { TAIQuotaOverview, TAIQuotaWindow } from "@plane/types";

import { useBillingFormat } from "../billing/use-billing-format";
import { FiguresForm } from "./figures-form";
import { AI_WINDOWS, aiQuotaService } from "./shared";

type TWorkspace = TAIQuotaOverview["workspaces"][number];

export function WorkspaceRow({ workspace, onChanged }: { workspace: TWorkspace; onChanged: () => Promise<unknown> }) {
  const { t, formatNumber } = useBillingFormat();
  const own = Object.fromEntries(AI_WINDOWS.map((w) => [w, workspace.own[`tokens_${w}`]])) as Record<
    TAIQuotaWindow,
    number | null
  >;

  return (
    <div className="flex flex-col gap-2 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-body-sm-medium text-primary">{workspace.name}</span>
        <span dir="ltr" className="text-body-xs-regular text-tertiary">
          {workspace.slug}
        </span>
        {AI_WINDOWS.some((w) => own[w] !== null) && <Badge size="xs" variant="brand" label={t("ai_quota.own")} />}
      </div>
      <span className="text-body-xs-regular text-secondary">
        {AI_WINDOWS.map(
          (w) =>
            `${t(`ai_quota.window_${w}`)}: ${formatNumber(workspace.used[w])} / ${formatNumber(workspace.limits[w])}`
        ).join(" · ")}
      </span>
      <FiguresForm
        values={own}
        placeholder={t("ai_quota.from_plan")}
        onSave={async (values) => {
          await aiQuotaService.setWorkspaceShare(workspace.id, {
            tokens_5h: values["5h"],
            tokens_daily: values.daily,
            tokens_weekly: values.weekly,
          });
          await onChanged();
        }}
      />
    </div>
  );
}
