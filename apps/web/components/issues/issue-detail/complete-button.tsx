/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProjectState } from "@/hooks/store/use-project-state";
// local imports
import type { TIssueOperations } from "./root";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  issueOperations: TIssueOperations;
};

/** pasa el ticket al primer estado terminado del proyecto. no aparece si ya está terminado o cancelado. */
export const IssueCompleteButton = observer(function IssueCompleteButton(props: Props) {
  const { workspaceSlug, projectId, issueId, issueOperations } = props;
  // states
  const [isSaving, setIsSaving] = useState(false);
  // hooks
  const { t } = useTranslation();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getProjectStates, getStateById } = useProjectState();
  // derived values
  const currentGroup = getStateById(getIssueById(issueId)?.state_id)?.group;
  const completedState = getProjectStates(projectId)?.find((state) => state.group === "completed");

  if (!completedState || !currentGroup || ["completed", "cancelled"].includes(currentGroup)) return null;

  const handleComplete = async () => {
    setIsSaving(true);
    await issueOperations.update(workspaceSlug, projectId, issueId, { state_id: completedState.id });
    setIsSaving(false);
  };

  return (
    <Button
      type="button"
      variant="primary"
      size="sm"
      stretch="auto"
      label={t("issue.mark_as_completed")}
      disabled={isSaving}
      onClick={() => void handleComplete()}
    />
  );
});
