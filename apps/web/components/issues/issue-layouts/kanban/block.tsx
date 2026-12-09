/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { MutableRefObject } from "react";
import { useEffect, useRef, useState } from "react";
import { combine } from "@atlaskit/pragmatic-drag-and-drop/combine";
import { draggable, dropTargetForElements } from "@atlaskit/pragmatic-drag-and-drop/element/adapter";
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
import { MultipleSelectEntityAction } from "@/components/core/multiple-select";
import RenderIfVisible from "@/components/core/render-if-visible-HOC";
import { HIGHLIGHT_CLASS, getIssueBlockId } from "@/components/issues/issue-layouts/utils";
import { IssueIdentifier } from "@/components/issues/issue-detail/issue-identifier";
import { STILL_CARD_CLASSNAME, TicketTimes, useTicketTimes } from "@/components/tienda-negocio/board-times";
import { CardCover, CardCoverMenuProvider } from "@/components/tienda-negocio/card-cover";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useKanbanView } from "@/hooks/store/use-kanban-view";
import { useMultipleSelectStore } from "@/hooks/store/use-multiple-select-store";
import { useProject } from "@/hooks/store/use-project";
import useIssuePeekOverviewRedirection from "@/hooks/use-issue-peek-overview-redirection";
import { usePlatformOS } from "@/hooks/use-platform-os";
// local components
import type { TRenderQuickActions } from "../list/list-view-types";
import { IssueSelectionMenuProvider } from "../quick-action-dropdowns/selection-menu";
import { IssueProperties } from "../properties/all-properties";
import { useTeamColor } from "../properties/use-team-color";
import { getKanbanSelectionGroupId, useKanbanSelection } from "./selection";

interface IssueBlockProps {
  issueId: string;
  groupId: string;
  subGroupId: string;
  issuesMap: IIssueMap;
  displayProperties: IIssueDisplayProperties | undefined;
  draggableId: string;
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
  selectionGroupId: string;
  canSelect: boolean;
  displayProperties: IIssueDisplayProperties | undefined;
  updateIssue: ((projectId: string | null, issueId: string, data: Partial<TIssue>) => Promise<void>) | undefined;
  quickActions: TRenderQuickActions;
  isReadOnly: boolean;
  isEpic?: boolean;
  hasTeam?: boolean;
}

const KanbanIssueDetailsBlock = observer(function KanbanIssueDetailsBlock(props: IssueDetailsBlockProps) {
  const {
    cardRef,
    issue,
    selectionGroupId,
    canSelect,
    updateIssue,
    quickActions,
    isReadOnly,
    displayProperties,
    isEpic = false,
    hasTeam = false,
  } = props;
  // refs
  const menuActionRef = useRef<HTMLButtonElement | null>(null);
  // states
  const [isMenuActive, setIsMenuActive] = useState(false);
  // hooks
  const { isMobile } = usePlatformOS();
  const selectionHelpers = useKanbanSelection();
  const { isSelectionActive } = useMultipleSelectStore();
  const times = useTicketTimes(issue.id);
  const { workspaceSlug } = useParams();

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
      <CardCover issueId={issue.id} />
      <div className="relative flex items-center gap-1.5">
        {/* casilla para elegir varios: aparece al pasar el mouse y queda a la vista mientras haya alguno elegido */}
        {selectionHelpers && canSelect && (
          // la tarjeta es un link: sin esto, marcar la casilla abriría el ticket
          // oxlint-disable-next-line jsx_a11y/click-events-have-key-events oxlint-disable-next-line jsx_a11y/no-static-element-interactions
          <span
            className={cn("flex", {
              "opacity-0 transition-opacity group-focus-within/kanban-block:opacity-100 group-hover/kanban-block:opacity-100":
                !isSelectionActive && !isMobile,
            })}
            onClickCapture={(e) => e.preventDefault()}
          >
            <MultipleSelectEntityAction groupId={selectionGroupId} id={issue.id} selectionHelpers={selectionHelpers} />
          </span>
        )}
        {/* la cinta del equipo, como las etiquetas de trello: el color sale del --color-equipo de la tarjeta */}
        {hasTeam && <span aria-hidden className="h-1.5 w-7 shrink-0 rounded-full bg-(--color-equipo)" />}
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
          {/* suma "seleccionar" al menú de "⋯" y del clic derecho */}
          <IssueSelectionMenuProvider
            canSelect={canSelect}
            groupId={selectionGroupId}
            issueId={issue.id}
            selectionHelpers={selectionHelpers}
          >
            {/* suma "cambiar portada" al mismo menú */}
            <CardCoverMenuProvider
              workspaceSlug={workspaceSlug?.toString() ?? ""}
              projectId={issue.project_id}
              issueId={issue.id}
              canEdit={!isReadOnly}
            >
              {quickActions({
                issue,
                parentRef: cardRef,
                customActionButton,
              })}
            </CardCoverMenuProvider>
          </IssueSelectionMenuProvider>
        </div>
      </div>

      <Tooltip label={issue.name} layout="stacked" disabled={isMobile}>
        <div className="w-full text-body-sm-medium break-words text-primary">
          <span>{issue.name}</span>
        </div>
      </Tooltip>

      {/* la línea punteada del talón de un ticket separa lo que se lee de lo que se toca */}
      <div className="-mx-3 flex flex-col gap-2 border-t border-dashed border-subtle-1 px-3 pt-2.5">
        <IssueProperties
          className="flex flex-wrap items-center gap-2 whitespace-nowrap text-tertiary"
          issue={issue}
          displayProperties={displayProperties}
          activeLayout="Kanban"
          updateIssue={updateIssue}
          isReadOnly={isReadOnly}
          isEpic={isEpic}
        />

        <TicketTimes times={times} />
      </div>
    </>
  );
});

export const KanbanIssueBlock = observer(function KanbanIssueBlock(props: IssueBlockProps) {
  const {
    issueId,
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
  const teamColor = useTeamColor(issue?.label_ids);
  const isStill = !!useTicketTimes(issue?.id).still;

  const { setIsDragging: setIsKanbanDragging } = useKanbanView();

  const [isDraggingOverBlock, setIsDraggingOverBlock] = useState(false);
  const [isCurrentBlockDragging, setIsCurrentBlockDragging] = useState(false);

  const canEditIssueProperties = canEditProperties(issue?.project_id ?? undefined);

  const isDragAllowed = canDragIssuesInCurrentGrouping && !issue?.tempId && canEditIssueProperties;
  const selectionHelpers = useKanbanSelection();
  const canSelect =
    !!selectionHelpers && !selectionHelpers.isSelectionDisabled && canEditIssueProperties && !issue?.tempId && !isEpic;
  const isSelected = canSelect && selectionHelpers.getIsEntitySelected(issueId);
  const { isSelectionActive } = useMultipleSelectStore();
  const selectionGroupId = getKanbanSelectionGroupId(groupId, subGroupId);

  // mientras se están eligiendo tickets, tocar cualquier parte de la tarjeta la marca o desmarca, en vez de abrirla
  const handleCardClick = (event: React.MouseEvent) => {
    if (canSelect && isSelectionActive) selectionHelpers.handleEntityClick(event, issueId, selectionGroupId);
    else if (issue) handleIssuePeekOverview(issue);
  };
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

  // Make Issue block both as as Draggable and,
  // as a DropTarget for other issues being dragged to get the location of drop
  useEffect(() => {
    const element = cardRef.current;

    if (!element) return;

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
        element,
        canDrop: ({ source }) => source?.data?.id !== issue?.id && canDropOverIssue,
        getData: () => ({ id: issue?.id, type: "ISSUE" }),
        onDragEnter: () => {
          setIsDraggingOverBlock(true);
        },
        onDragLeave: () => {
          setIsDraggingOverBlock(false);
        },
        onDrop: () => {
          setIsDraggingOverBlock(false);
        },
      })
    );
    // oxlint-disable-next-line eslint-plugin-react-hooks/exhaustive-deps
  }, [cardRef?.current, issue?.id, isDragAllowed, canDropOverIssue, setIsCurrentBlockDragging, setIsDraggingOverBlock]);

  if (!issue) return null;

  return (
    <>
      <DropIndicator isVisible={!isCurrentBlockDragging && isDraggingOverBlock} />
      <div
        id={`issue-${issueId}`}
        data-tour="tarjeta"
        // make Z-index higher at the beginning of drag, to have a issue drag image of issue block without any overlaps
        className={cn("group/kanban-block relative mb-2", { "z-[1]": isCurrentBlockDragging })}
        onDragStart={() => {
          if (isDragAllowed) setIsCurrentBlockDragging(true);
          else {
            setToast({
              type: "warning",
              title: "No se puede mover el ticket",
              message: !canEditIssueProperties
                ? "No tenés permiso para mover este ticket"
                : "Con esta agrupación no se puede arrastrar y soltar",
            });
          }
        }}
      >
        <ControlLink
          id={getIssueBlockId(issueId, groupId, subGroupId)}
          href={workItemLink}
          ref={cardRef}
          className={cn(
            // como una tarjeta de papel: sin borde, con el canto de abajo marcado. al pasar el mouse se levanta un poco.
            // solo se animan la posición y la sombra, que no recalculan nada del resto del tablero
            "block w-full rounded-[10px] border border-transparent bg-layer-2 p-3 text-body-xs-regular shadow-[0_1px_0_rgb(9_30_66/0.2),0_0_0_1px_rgb(9_30_66/0.07)] transition-[transform,box-shadow] duration-150 ease-out hover:-translate-y-px hover:shadow-[0_3px_0_-1px_rgb(9_30_66/0.22),0_0_0_1px_rgb(9_30_66/0.12)] dark:shadow-[0_1px_0_rgb(0_0_0/0.55),0_0_0_1px_rgb(255_255_255/0.07)] dark:hover:shadow-[0_3px_0_-1px_rgb(0_0_0/0.6),0_0_0_1px_rgb(255_255_255/0.14)]",
            { [STILL_CARD_CLASSNAME]: isStill },
            { "hover:cursor-pointer": isDragAllowed },
            { "border border-accent-strong hover:border-accent-strong": getIsIssuePeeked(issue.id) },
            { "border-accent-strong bg-accent-primary/5": isSelected },
            { "z-[100] bg-layer-1": isCurrentBlockDragging }
          )}
          style={teamColor.style}
          onClick={handleCardClick}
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
              selectionGroupId={selectionGroupId}
              canSelect={canSelect}
              displayProperties={displayProperties}
              updateIssue={updateIssue}
              quickActions={quickActions}
              isReadOnly={!canEditIssueProperties}
              isEpic={isEpic}
              hasTeam={!!teamColor.style}
            />
          </RenderIfVisible>
        </ControlLink>
      </div>
    </>
  );
});
