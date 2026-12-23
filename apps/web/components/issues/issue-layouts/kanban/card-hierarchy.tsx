/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { SubWorkItemsOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TIssue } from "@plane/types";
// components
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { getWorkItemAncestors } from "@/components/issues/work-item-path/ancestors";
import { useWorkItemAncestors } from "@/components/issues/work-item-path/use-work-item-ancestors";
// helpers
import { SUBTASK_CARD_HIERARCHY_FLAG_CODE } from "@/helpers/subtask-card-hierarchy";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";

// the edge colour repeats the level badge: level 2, level 3, and everything deeper
const LEVEL_EDGE_COLORS = ["#378add", "#7f77dd", "#d85a30"];
const BADGE_CLASS = "inline-flex shrink-0 items-center gap-1 rounded-sm bg-layer-1 px-1.5 text-caption-sm-medium";

const useCardHierarchyEnabled = () => {
  const { workspaceSlug } = useParams();
  const { allowed } = useWorkspaceFeatureAccess(workspaceSlug?.toString(), SUBTASK_CARD_HIERARCHY_FLAG_CODE);
  return allowed === true;
};

/** What a sub-item card belongs to: its parent, how deep it sits, and a coloured start edge. */
export const WorkItemCardHierarchy = observer(function WorkItemCardHierarchy({ issue }: { issue: TIssue }) {
  const { t } = useTranslation();
  const { workspaceSlug } = useParams();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const isShown = useCardHierarchyEnabled() && !!issue.parent_id;
  // loads the parents the board does not have, only for a card that shows them
  const ancestors = useWorkItemAncestors(workspaceSlug?.toString(), isShown ? issue.id : undefined);

  if (!isShown) return null;

  const parent = ancestors.at(-1);
  // the level is known only once the whole path up to the top item is loaded
  const isPathComplete = !getWorkItemAncestors(issue.id, getIssueById).missingId;
  const level = isPathComplete ? ancestors.length + 1 : undefined;
  const hasHigherParents = !!(issue.parent_id && getIssueById(issue.parent_id)?.parent_id);

  return (
    <>
      <span
        aria-hidden
        className="pointer-events-none absolute inset-y-0 start-0 w-[3px] rounded-s-lg"
        style={{ backgroundColor: LEVEL_EDGE_COLORS[Math.min(level ?? 2, 4) - 2] }}
      />
      <div className="-mb-1.5 flex min-w-0 items-center gap-1.5 text-caption-sm-regular text-tertiary">
        <SubWorkItemsOutline className="size-3 shrink-0" />
        {hasHigherParents && <span className="shrink-0">…</span>}
        <span className="truncate" title={parent?.name}>
          {parent ? `${parent.label} · ${parent.name}` : t("issue.card_hierarchy.sub_item")}
        </span>
        {level && <span className={`${BADGE_CLASS} ms-auto`}>{t("issue.card_hierarchy.level", { level })}</span>}
      </div>
    </>
  );
});

/** How many sub-items a card has, spelled out so parents stand apart from leaves. */
export const WorkItemCardChildrenBadge = observer(function WorkItemCardChildrenBadge({ issue }: { issue: TIssue }) {
  const { t } = useTranslation();
  const isEnabled = useCardHierarchyEnabled();
  const count = issue.sub_issues_count ?? 0;

  if (!isEnabled || count === 0) return null;

  return (
    <div className="-my-1 flex">
      <span className={`${BADGE_CLASS} text-secondary`}>
        <SubWorkItemsOutline className="size-3" />
        {t("issue.card_hierarchy.children", { count })}
      </span>
    </div>
  );
});
