/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { MutableRefObject } from "react";
import { useEffect, useRef, useState } from "react";
import { combine } from "@atlaskit/pragmatic-drag-and-drop/combine";
import type { ElementDropTargetEventBasePayload } from "@atlaskit/pragmatic-drag-and-drop/element/adapter";
import { draggable, dropTargetForElements } from "@atlaskit/pragmatic-drag-and-drop/element/adapter";
import type { Edge } from "@atlaskit/pragmatic-drag-and-drop-hitbox/closest-edge";
import { attachClosestEdge, extractClosestEdge } from "@atlaskit/pragmatic-drag-and-drop-hitbox/closest-edge";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane helpers
import { MoreHorizontalOutline } from "@makeplane/propel/icons";
import { useOutsideClickDetector } from "@plane/hooks";
// types
import { setToast } from "@plane/blocks/toast";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import type { TIssue, IIssueDisplayProperties, IIssueMap } from "@plane/types";
import { EIssueServiceType } from "@plane/types";
// ui
import { ControlLink } from "@plane/blocks/layout";
import { DropIndicator } from "@plane/blocks/common";
import { cn, generateWorkItemLink } from "@plane/utils";
// components
import RenderIfVisible from "@/components/core/render-if-visible-HOC";
import { HIGHLIGHT_CLASS, getIssueBlockId } from "@/components/issues/issue-layouts/utils";
import { IssueIdentifier } from "@/components/issues/issue-detail/issue-identifier";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useKanbanView } from "@/hooks/store/use-kanban-view";
import { useProject } from "@/hooks/store/use-project";
import useIssuePeekOverviewRedirection from "@/hooks/use-issue-peek-overview-redirection";
import { usePlatformOS } from "@/hooks/use-platform-os";
// local components
import type { TRenderQuickActions } from "../list/list-view-types";
import { IssueProperties } from "../properties/all-properties";

interface IssueBlockProps {
  issueId: string;
  groupId: string;
  subGroupId: string;
  issuesMap: IIssueMap;
  displayProperties: IIssueDisplayProperties | undefined;
  draggableId: string;
  isFirst: boolean;
  canDropOverIssue: boolean;
  canDragIssuesInCurrentGrouping: boolean;
  updateIssue: ((projectId: string | null, issueId: string, data: Partial<TIssue>) => Promise<void>) | undefined;
  quickActions: TRenderQuickActions;
  canEditProperties: (projectId: string | undefined) => boolean;
  scrollableContainerRef?: MutableRefObject<HTMLDivElement | null>;
  shouldRenderByDefault?: boolean;
  isEpic?: boolean;
}

interface IssueDetailsBlockProps {
  cardRef: React.RefObject<HTMLElement | null>;
  issue: TIssue;
  displayProperties: IIssueDisplayProperties | undefined;
  updateIssue: ((projectId: string | null, issueId: string, data: Partial<TIssue>) => Promise<void>) | undefined;
  quickActions: TRenderQuickActions;
  isReadOnly: boolean;
  isEpic?: boolean;
}

const KanbanIssueDetailsBlock = observer(function KanbanIssueDetailsBlock(props: IssueDetailsBlockProps) {
  const { cardRef, issue, updateIssue, quickActions, isReadOnly, displayProperties, isEpic = false } = props;
  // refs
  const menuActionRef = useRef<HTMLButtonElement | null>(null);
  // states
  const [isMenuActive, setIsMenuActive] = useState(false);
  // hooks
  const { isMobile } = usePlatformOS();

  const customActionButton = (
    // The quick-action menu grafts its trigger behaviour (and accessible name) onto this element via
    // MenuTrigger render, so it has to be a real button.
    <button
      type="button"
      ref={menuActionRef}
      className={`flex h-full w-full cursor-pointer items-center rounded-sm p-1 hover:bg-layer-1 ${
        isMenuActive ? "bg-layer-1 text-primary" : "text-secondary"
      }`}
      onClick={() => setIsMenuActive(!isMenuActive)}
    >
      <MoreHorizontalOutline className="h-3.5 w-3.5" />
    </button>
  );

  // oxlint-disable-next-line unicorn/consistent-function-scoping
  const handleEventPropagation = (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
  };

  useOutsideClickDetector(menuActionRef, () => setIsMenuActive(false));

  return (
    <>
      <div className="relative">
        {issue.project_id && (
          <IssueIdentifier
            issueId={issue.id}
            projectId={issue.project_id}
            size="xs"
            variant="tertiary"
            displayProperties={displayProperties}
          />
        )}
        {/* oxlint-disable-next-line jsx_a11y/click-events-have-key-events oxlint-disable-next-line jsx_a11y/no-static-element-interactions */}
        <div
          className={cn("absolute -top-1 right-0", {
            "invisible group-focus-within/kanban-block:visible group-hover/kanban-block:visible has-[[data-popup-open]]:visible":
              !isMobile,
            "!visible": isMenuActive,
          })}
          onClick={handleEventPropagation}
        >
          {quickActions({
            issue,
            parentRef: cardRef,
            customActionButton,
          })}
        </div>
      </div>

      <Tooltip label={issue.name} layout="stacked" disabled={isMobile}>
        <div className="w-full text-body-sm-medium break-words text-primary">
          <span>{issue.name}</span>
        </div>
      </Tooltip>

      <IssueProperties
        className="flex flex-wrap items-center gap-2 whitespace-nowrap text-tertiary"
        issue={issue}
        displayProperties={displayProperties}
        activeLayout="Kanban"
        updateIssue={updateIssue}
        isReadOnly={isReadOnly}
        isEpic={isEpic}
      />
    </>
  );
});

export const KanbanIssueBlock = observer(function KanbanIssueBlock(props: IssueBlockProps) {
  const {
    issueId,
    isFirst,
    groupId,
    subGroupId,
    issuesMap,
    displayProperties,
    canDropOverIssue,
    canDragIssuesInCurrentGrouping,
    updateIssue,
    quickActions,
    canEditProperties,
    scrollableContainerRef,
    shouldRenderByDefault,
    isEpic = false,
  } = props;

  const dropTargetRef = useRef<HTMLDivElement | null>(null);
  const cardRef = useRef<HTMLAnchorElement | null>(null);
  // router
  const { workspaceSlug: routerWorkspaceSlug } = useParams();
  const workspaceSlug = routerWorkspaceSlug?.toString();
  // hooks
  const { getProjectIdentifierById } = useProject();
  const { getIsIssuePeeked } = useIssueDetail(isEpic ? EIssueServiceType.EPICS : EIssueServiceType.ISSUES);
  const { handleRedirection } = useIssuePeekOverviewRedirection(isEpic);
  const { isMobile } = usePlatformOS();

  // handlers
  const handleIssuePeekOverview = (issue: TIssue) => handleRedirection(workspaceSlug, issue, isMobile);

  const issue = issuesMap[issueId];

  const { setIsDragging: setIsKanbanDragging } = useKanbanView();

  const [closestEdge, setClosestEdge] = useState<Edge | null>(null);
  const [isCurrentBlockDragging, setIsCurrentBlockDragging] = useState(false);

  const canEditIssueProperties = canEditProperties(issue?.project_id ?? undefined);

  const isFirstInColumn = isFirst && subGroupId === "null";
  const isDragAllowed = canDragIssuesInCurrentGrouping && !issue?.tempId && canEditIssueProperties;
  const projectIdentifier = getProjectIdentifierById(issue?.project_id);

  const workItemLink = generateWorkItemLink({
    workspaceSlug,
    projectId: issue?.project_id,
    issueId,
    projectIdentifier,
    sequenceId: issue?.sequence_id,
    isEpic,
    isArchived: !!issue?.archived_at,
  });

  useOutsideClickDetector(cardRef, () => {
    cardRef?.current?.classList?.remove(HIGHLIGHT_CLASS);
  });

  // Include the gap in the drop target, but measure the edge against the card itself.
  useEffect(() => {
    const element = cardRef.current;
    const dropTarget = dropTargetRef.current;
    if (!element || !dropTarget) return;

    const updateIndicator = ({ self, source }: ElementDropTargetEventBasePayload) => {
      const edge = extractClosestEdge(self.data);
      const neighbor = edge === "top" ? dropTarget.previousElementSibling : dropTarget.nextElementSibling;
      // A slot touching the source would leave the card in place.
      setClosestEdge(neighbor?.contains(source.element) ? null : edge);
    };

    return combine(
      draggable({
        element,
        dragHandle: element,
        canDrag: () => isDragAllowed,
        getInitialData: () => ({ id: issue?.id, type: "ISSUE" }),
        onDragStart: () => {
          setIsCurrentBlockDragging(true);
          setIsKanbanDragging(true);
        },
        onDrop: () => {
          setIsKanbanDragging(false);
          setIsCurrentBlockDragging(false);
        },
      }),
      dropTargetForElements({
        element: dropTarget,
        canDrop: () => canDropOverIssue,
        getData: ({ input }) =>
          attachClosestEdge({ id: issue.id, type: "ISSUE" }, { input, element, allowedEdges: ["top", "bottom"] }),
        onDragEnter: updateIndicator,
        onDrag: updateIndicator,
        onDragLeave: () => setClosestEdge(null),
        onDrop: () => setClosestEdge(null),
      })
    );
  }, [issue?.id, isDragAllowed, canDropOverIssue, setIsKanbanDragging]);

  if (!issue) return null;

  return (
    <div
      ref={dropTargetRef}
      id={`issue-${issueId}`}
      // make Z-index higher at the beginning of drag, to have a issue drag image of issue block without any overlaps
      className={cn("relative pt-1 pb-1.5", {
        "pt-2.5": isFirstInColumn,
        "pt-0.5": isFirst && !isFirstInColumn,
        "z-[1]": isCurrentBlockDragging,
      })}
      onDragStart={() => {
        if (isDragAllowed) setIsCurrentBlockDragging(true);
        else {
          setToast({
            type: "warning",
            title: "Cannot move work item",
            message: !canEditIssueProperties
              ? "You are not allowed to move this work item"
              : "Drag and drop is disabled for the current grouping",
          });
        }
      }}
    >
      <DropIndicator
        isVisible={!isCurrentBlockDragging && !!closestEdge}
        classNames={cn("pointer-events-none absolute", closestEdge === "bottom" ? "-bottom-0.5" : "top-0", {
          "top-1": closestEdge === "top" && isFirstInColumn,
        })}
      />
      <ControlLink
        id={getIssueBlockId(issueId, groupId, subGroupId)}
        href={workItemLink}
        ref={cardRef}
        className={cn(
          "group/kanban-block block w-full rounded-lg border border-subtle-1 bg-layer-2 p-3 text-body-xs-regular outline-[0.5px] outline-transparent transition-all hover:border-strong hover:shadow-raised-200",
          { "hover:cursor-pointer": isDragAllowed },
          { "border border-accent-strong hover:border-accent-strong": getIsIssuePeeked(issue.id) },
          { "z-[100] bg-layer-1": isCurrentBlockDragging }
        )}
        onClick={() => handleIssuePeekOverview(issue)}
        disabled={!!issue?.tempId}
      >
        <RenderIfVisible
          classNames="flex flex-col gap-3"
          root={scrollableContainerRef}
          defaultHeight="100px"
          horizontalOffset={100}
          verticalOffset={200}
          defaultValue={shouldRenderByDefault}
        >
          <KanbanIssueDetailsBlock
            cardRef={cardRef}
            issue={issue}
            displayProperties={displayProperties}
            updateIssue={updateIssue}
            quickActions={quickActions}
            isReadOnly={!canEditIssueProperties}
            isEpic={isEpic}
          />
        </RenderIfVisible>
      </ControlLink>
    </div>
  );
});
