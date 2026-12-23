/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Command } from "cmdk";
import { observer } from "mobx-react";
// plane imports
import { MODULE_STATUS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { ModuleStatusIcon } from "@plane/blocks/icons";
import type { TModuleStatus } from "@plane/types";
// local imports
import { PowerKModalCommandItem } from "../../../modal/command-item";
import { useParams } from "next/navigation";
import { restrictCancelled } from "@/components/project/project-manager-access.helpers";
import { useProjectManagerAccess } from "@/components/project/use-project-manager-access";
import { useProjectCapabilities } from "@/hooks/use-effective-capabilities";

type Props = {
  handleSelect: (data: TModuleStatus) => void;
  value: TModuleStatus;
};

export const PowerKModuleStatusMenu = observer(function PowerKModuleStatusMenu(props: Props) {
  const { handleSelect, value } = props;
  // translation
  const { t } = useTranslation();
  const { workspaceSlug, projectId } = useParams();
  const { canManage } = useProjectManagerAccess(workspaceSlug?.toString(), projectId?.toString());
  const { hasCapability } = useProjectCapabilities(workspaceSlug?.toString(), projectId?.toString());
  const canCancel = hasCapability("work_item.cancel_estimate", canManage);
  const statuses = restrictCancelled(
    MODULE_STATUS,
    (status) => status.value === "cancelled",
    MODULE_STATUS.find((status) => status.value === value),
    canCancel
  );

  return (
    <Command.Group>
      {statuses.map((status) => (
        <PowerKModalCommandItem
          key={status.value}
          iconNode={<ModuleStatusIcon status={status.value} className="size-3.5 shrink-0" />}
          label={t(status.i18n_label)}
          isSelected={status.value === value}
          onSelect={() => handleSelect(status.value)}
        />
      ))}
    </Command.Group>
  );
});
