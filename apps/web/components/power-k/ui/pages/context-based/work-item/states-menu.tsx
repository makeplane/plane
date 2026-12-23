/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Command } from "cmdk";
import { observer } from "mobx-react";
// plane types
import { useParams } from "next/navigation";
import type { TIssue } from "@plane/types";
import { Spinner } from "@plane/blocks/spinner";
// hooks
import { useProjectState } from "@/hooks/store/use-project-state";
// local imports
import { PowerKProjectStatesMenuItems } from "./state-menu-item";
import { restrictCancelled } from "@/components/project/project-manager-access.helpers";
import { useProjectManagerAccess } from "@/components/project/use-project-manager-access";
import { useProjectCapabilities } from "@/hooks/use-effective-capabilities";

type Props = {
  handleSelect: (stateId: string) => void;
  workItemDetails: TIssue;
};

export const PowerKProjectStatesMenu = observer(function PowerKProjectStatesMenu(props: Props) {
  const { workItemDetails } = props;
  // router
  const { workspaceSlug } = useParams();
  // store hooks
  const { getProjectStateIds, getStateById } = useProjectState();
  // derived values
  const { canManage } = useProjectManagerAccess(workspaceSlug?.toString(), workItemDetails.project_id);
  const { hasCapability } = useProjectCapabilities(workspaceSlug?.toString(), workItemDetails.project_id);
  const canCancel = hasCapability("work_item.cancel_estimate", canManage);
  const projectStateIds = workItemDetails.project_id ? getProjectStateIds(workItemDetails.project_id) : undefined;
  const projectStates = projectStateIds ? projectStateIds.map((stateId) => getStateById(stateId)) : undefined;
  const knownStates = projectStates ? projectStates.filter((state) => !!state) : undefined;
  const filteredProjectStates = knownStates
    ? restrictCancelled(
        knownStates,
        (state) => state.group === "cancelled",
        knownStates.find((state) => state.id === workItemDetails.state_id),
        canCancel
      )
    : undefined;

  if (!filteredProjectStates) return <Spinner />;

  return (
    <Command.Group>
      <PowerKProjectStatesMenuItems
        {...props}
        projectId={workItemDetails.project_id ?? undefined}
        selectedStateId={workItemDetails.state_id ?? undefined}
        states={filteredProjectStates}
        workspaceSlug={workspaceSlug?.toString()}
      />
    </Command.Group>
  );
});
