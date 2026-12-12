/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useParams } from "next/navigation";
// plane imports
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { BlockedIcon, BlockerIcon } from "@plane/blocks/icons";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// local imports
import type { TWorkItemBlocks } from "./blocked-work-items.service";
import { useWorkItemBlockers } from "./use-work-item-blockers";

type Props = {
  issueId: string;
  className?: string;
};

function BlockIcon(props: { label: string; className: string; children: React.ReactNode }) {
  return (
    <Tooltip label={props.label} layout="stacked">
      <span
        role="img"
        aria-label={props.label}
        className={cn("flex size-4 items-center justify-center", props.className)}
      >
        {props.children}
      </span>
    </Tooltip>
  );
}

/**
 * Icons for a work item that waits for another one, or that others wait for; hovering names them.
 * A card is already a link, so these are not.
 */
export function WorkItemBlockedMark({ issueId, className }: Props) {
  const { t } = useTranslation();
  const { workspaceSlug } = useParams();
  const { blocked_by: blockedBy, blocking } = useWorkItemBlockers(workspaceSlug?.toString(), issueId);

  if (blockedBy.length === 0 && blocking.length === 0) return null;

  const names = (items: TWorkItemBlocks["blocked_by"]) =>
    items
      .map((item) =>
        item.id ? `${item.project_identifier}-${item.sequence_id} ${item.name}` : t("issue.blocked.hidden")
      )
      .join(", ");

  return (
    <span className={cn("flex shrink-0 items-center gap-1", className)}>
      {blockedBy.length > 0 && (
        <BlockIcon label={`${t("issue.blocked.by")}: ${names(blockedBy)}`} className="text-danger-primary">
          <BlockedIcon height="14" width="14" />
        </BlockIcon>
      )}
      {blocking.length > 0 && (
        <BlockIcon label={`${t("issue.blocked.blocking")}: ${names(blocking)}`} className="text-warning-primary">
          <BlockerIcon height="14" width="14" />
        </BlockIcon>
      )}
    </span>
  );
}
