import { observer } from "mobx-react";
// local imports
import type { TIssueOperations } from "../issue-detail";
import { IssueDetailSidebarSections } from "../issue-detail/sidebar-sections";

interface IPeekOverviewProperties {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  disabled: boolean;
  issueOperations: TIssueOperations;
}

export const PeekOverviewProperties = observer(function PeekOverviewProperties(props: IPeekOverviewProperties) {
  const { workspaceSlug, projectId, issueId, issueOperations, disabled } = props;

  return (
    <div className="flex w-full flex-col gap-4 py-6">
      <IssueDetailSidebarSections
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        issueId={issueId}
        issueOperations={issueOperations}
        disabled={disabled}
      />
    </div>
  );
});
