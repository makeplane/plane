/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { WorkItemsOutline } from "@makeplane/propel/icons";
// plane imports
import { EntityDetailWidgetToolbarGroup, EntityDetailWidgetToolbarTextButton } from "@plane/blocks/entity-detail";
import { useTranslation } from "@plane/i18n";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
// local imports
import { ApplyTemplateDialog } from "./apply-dialog";
import { useCanCreateTasks } from "./use-can-create-tasks";

type Props = { workspaceSlug: string; projectId: string; issueId: string; disabled: boolean };

/** "Apply template" in the toolbar of a product; nothing for other work items. */
export const ApplyTemplateAction = observer(function ApplyTemplateAction(props: Props) {
  const { workspaceSlug, projectId, issueId, disabled } = props;
  const { t } = useTranslation();
  const [isOpen, setIsOpen] = useState(false);
  const canCreateTasks = useCanCreateTasks(workspaceSlug);
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const product = getIssueById(issueId);

  if (product?.kind !== "product" || product.archived_at || disabled || !canCreateTasks(projectId)) return null;

  return (
    <EntityDetailWidgetToolbarGroup>
      <EntityDetailWidgetToolbarTextButton
        icon={<WorkItemsOutline className="size-3.5 shrink-0" />}
        label={t("work_item_template.apply.action")}
        onClick={() => setIsOpen(true)}
      />
      {isOpen && (
        <ApplyTemplateDialog
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          productId={issueId}
          onClose={() => setIsOpen(false)}
        />
      )}
    </EntityDetailWidgetToolbarGroup>
  );
});
