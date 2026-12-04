/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef } from "react";
import { observer } from "mobx-react";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { PriorityIcon, StateGroupIcon } from "@plane/blocks/icons";
import { getTicketLabelShortName, sortTicketLabels } from "@plane/blocks/work-item-properties";
import type { TIssue } from "@plane/types";
import { cn, generateWorkItemLink, getIssueDueDateClassName, renderFormattedDate } from "@plane/utils";
// components
import { ListItem } from "@/components/core/list";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useLabel } from "@/hooks/store/use-label";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";

// con más etiquetas el título queda sin lugar; las demás se ven al abrir el ticket
const MAX_LABELS = 2;

type Props = {
  ticket: TIssue;
  workspaceSlug: string;
};

/** un renglón de "mis tickets". al tocarlo, el ticket se abre al costado sin salir del inicio. */
export const MyTicketRow = observer(function MyTicketRow(props: Props) {
  const { ticket, workspaceSlug } = props;
  // refs
  const rowRef = useRef<HTMLDivElement>(null);
  // hooks
  const { setPeekIssue } = useIssueDetail();
  const { labelMap } = useLabel();
  const { getProjectIdentifierById } = useProject();
  const { getStateById } = useProjectState();
  // derived values
  const projectIdentifier = getProjectIdentifierById(ticket.project_id);
  const state = getStateById(ticket.state_id);
  const labels = sortTicketLabels((ticket.label_ids ?? []).flatMap((id) => labelMap[id] ?? [])).slice(0, MAX_LABELS);

  const openTicket = (event: React.MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    event.stopPropagation();
    if (ticket.project_id) setPeekIssue({ workspaceSlug, projectId: ticket.project_id, issueId: ticket.id });
  };

  return (
    <ListItem
      id={`issue-${ticket.id}`}
      parentRef={rowRef}
      itemLink={generateWorkItemLink({
        workspaceSlug,
        projectId: ticket.project_id,
        issueId: ticket.id,
        projectIdentifier,
        sequenceId: ticket.sequence_id,
      })}
      title={ticket.name}
      prependTitleElement={
        <div className="flex items-center gap-2">
          <Icon size="md" icon={<PriorityIcon priority={ticket.priority} />} />
          <span className="text-caption-md-regular whitespace-nowrap text-tertiary">
            {projectIdentifier}-{ticket.sequence_id}
          </span>
        </div>
      }
      quickActionElement={
        <div className="flex shrink-0 items-center gap-3 text-caption-md-regular text-secondary">
          {labels.map((label) => (
            <span key={label.id} className="hidden items-center gap-1.5 whitespace-nowrap lg:flex">
              <span className="size-2 rounded-full" style={{ backgroundColor: label.color }} />
              {getTicketLabelShortName(label.name)}
            </span>
          ))}
          {ticket.target_date && (
            <span
              className={cn(
                "whitespace-nowrap",
                getIssueDueDateClassName(ticket.target_date, state?.group ?? "backlog")
              )}
            >
              {renderFormattedDate(ticket.target_date, "d/M")}
            </span>
          )}
          {state && (
            <Tooltip label={state.name}>
              <span className="flex items-center gap-1.5 whitespace-nowrap">
                <Icon
                  size="md"
                  icon={<StateGroupIcon stateGroup={state.group} color={state.color} percentage={state.order} />}
                />
                <span className="hidden sm:inline">{state.name}</span>
              </span>
            </Tooltip>
          )}
        </div>
      }
      className="!min-h-11 !flex-row !gap-0 !px-3 !py-2"
      titleClassName="text-body-sm-medium"
      onItemClick={openTicket}
      preventDefaultProgress
    />
  );
});
