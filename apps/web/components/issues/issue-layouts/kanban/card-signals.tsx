/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useParams } from "next/navigation";
// plane imports
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { ProgressRing } from "@plane/blocks/progress";
import { useTranslation } from "@plane/i18n";
import type { TIssue } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { WorkItemBlockedMark } from "@/components/issues/work-item-blockers/blocked-mark";
import { WorkItemTimerBadge } from "@/components/time-tracking/work-item-timer-badge";
// helpers
import { WORK_ITEM_PROGRESS_FLAG_CODE } from "@/helpers/work-item-progress";

type Props = {
  issue: Pick<TIssue, "id" | "progress" | "parent_id">;
  className?: string;
};

/**
 * The state of a card at a glance, on the right of its identifier: from the right edge inwards
 * the progress ring, the running timer and the blocking icons.
 */
export function WorkItemCardSignals({ issue, className }: Props) {
  const { t } = useTranslation();
  const { workspaceSlug } = useParams();
  const { allowed: progressAllowed } = useWorkspaceFeatureAccess(
    workspaceSlug?.toString(),
    WORK_ITEM_PROGRESS_FLAG_CODE
  );

  // the rating belongs to tasks only, and shows while the progress flag is open to the workspace
  const showProgress = progressAllowed === true && !issue.parent_id;
  const progressLabel = `${t("issue.progress.label")}: ${issue.progress ?? 0}%`;

  return (
    // the order is by screen edge, so it must not mirror in a right-to-left language
    <div
      dir="ltr"
      data-testid="card-signals"
      className={cn("flex shrink-0 items-center gap-1.5 empty:hidden", className)}
    >
      <WorkItemBlockedMark issueId={issue.id} />
      <WorkItemTimerBadge issueId={issue.id} />
      {showProgress && (
        <Tooltip label={progressLabel} layout="stacked">
          <span className="flex">
            <ProgressRing value={issue.progress ?? 0} size={16} strokeWidth={3} aria-label={progressLabel} />
          </span>
        </Tooltip>
      )}
    </div>
  );
}
