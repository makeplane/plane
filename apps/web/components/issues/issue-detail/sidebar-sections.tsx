/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import {
  CompletedAtOutline,
  CreatedAtOutline,
  DonutOutline,
  DueDateOutline,
  LabelsOutline,
  ModuleOutline,
  ParentOutline,
  StartDateOutline,
  UpdatedAtOutline,
  UserOutline,
} from "@makeplane/propel/icons";
import { DateSelect } from "@plane/blocks/property-select";
import { useTranslation } from "@plane/i18n";
import {
  calculateTimeAgo,
  cn,
  getDate,
  getIssueDueDateClassName,
  renderFormattedDate,
  renderFormattedPayloadDate,
} from "@plane/utils";
// components
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import { IssueEstimateRows } from "@/components/estimates/issue-estimate-rows";
import { IssueParentSelectRoot } from "@/components/issues/parent-select-root";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserProfile } from "@/hooks/store/user";
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
// local imports
import { IssueLabel } from "./label";
import { IssueModuleSelect } from "./module-select";
import { WORK_ITEM_PROGRESS_FLAG_CODE } from "@/helpers/work-item-progress";
import { IssueProgressRating } from "./progress-rating";
import type { TIssueOperations } from "./root";
import { IssueDetailSidebarGroup } from "./sidebar-group";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  issueOperations: TIssueOperations;
  disabled: boolean;
  /** Show "Updated <time ago>" beside the Properties title (detail page). */
  showUpdatedMeta?: boolean;
};

const AUDIT_DATE_FORMAT = "MMM d, yyyy h:mma";

const formatAuditDate = (date: string | null | undefined) =>
  date ? renderFormattedDate(new Date(date), AUDIT_DATE_FORMAT) : undefined;

/**
 * Work item properties shared by the detail page sidebar and the peek overview: grouped into
 * collapsible "Details", "Estimate & Spend" and "Project structure" sections, followed by created/updated metadata.
 */
export const IssueDetailSidebarSections = observer(function IssueDetailSidebarSections(props: Props) {
  const { workspaceSlug, projectId, issueId, issueOperations, disabled, showUpdatedMeta = false } = props;
  // hooks
  const { t } = useTranslation();
  const { getProjectById } = useProject();
  const { areEstimateEnabledByProjectId } = useProjectEstimates();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getUserDetails } = useMember();
  const { getStateById } = useProjectState();
  const { data: userProfile } = useUserProfile();
  const { allowed: progressAllowed } = useWorkspaceFeatureAccess(workspaceSlug, WORK_ITEM_PROGRESS_FLAG_CODE);
  // derived values
  const issue = getIssueById(issueId);
  if (!issue) return null;

  const projectDetails = getProjectById(issue.project_id);
  const createdByDetails = getUserDetails(issue.created_by);
  const createdByName = createdByDetails?.display_name?.includes("-intake") ? "Projia" : createdByDetails?.display_name;
  const hasProjectStructureProperties = !!projectDetails?.module_view;

  const auditRows = [
    createdByName ? { key: "created_by", icon: UserOutline, text: `${t("common.created_by")} ${createdByName}` } : null,
    formatAuditDate(issue.created_at)
      ? {
          key: "created_on",
          icon: CreatedAtOutline,
          text: `${t("common.created_on")} ${formatAuditDate(issue.created_at)}`,
        }
      : null,
    formatAuditDate(issue.updated_at)
      ? {
          key: "updated_on",
          icon: UpdatedAtOutline,
          text: `${t("common.updated_on")} ${formatAuditDate(issue.updated_at)}`,
        }
      : null,
    formatAuditDate(issue.completed_at)
      ? {
          key: "completed_on",
          icon: CompletedAtOutline,
          text: `${t("common.completed_on")} ${formatAuditDate(issue.completed_at)}`,
        }
      : null,
  ].filter((row) => row !== null);

  return (
    <div className="flex w-full flex-col gap-5">
      <div className="flex w-full items-center justify-between gap-2">
        <h5 className="text-body-sm-semibold text-primary">{t("common.properties")}</h5>
        {showUpdatedMeta && issue.updated_at && (
          <span className="truncate text-caption-sm-regular text-tertiary">
            {t("issue.updated_time_ago", { time: calculateTimeAgo(issue.updated_at) })}
          </span>
        )}
      </div>

      <div className={cn("flex flex-col gap-5", { "opacity-60": disabled })}>
        <IssueDetailSidebarGroup label={t("common.details")}>
          <SidebarPropertyListItem icon={ParentOutline} label={t("common.parent")}>
            <IssueParentSelectRoot
              className="w-full grow"
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              issueId={issueId}
              issueOperations={issueOperations}
              disabled={disabled}
            />
          </SidebarPropertyListItem>

          <SidebarPropertyListItem icon={LabelsOutline} label={t("common.labels")}>
            <IssueLabel workspaceSlug={workspaceSlug} projectId={projectId} issueId={issueId} disabled={disabled} />
          </SidebarPropertyListItem>

          {/* Progress is a rating for tasks only, so sub-work items do not show it. */}
          {!issue.parent_id && progressAllowed === true && (
            <SidebarPropertyListItem icon={DonutOutline} label={t("issue.progress.label")}>
              <IssueProgressRating
                value={issue.progress}
                disabled={disabled}
                onChange={(val) => issueOperations.update(workspaceSlug, projectId, issueId, { progress: val })}
              />
            </SidebarPropertyListItem>
          )}

          <SidebarPropertyListItem icon={StartDateOutline} label={t("common.order_by.start_date")}>
            <DateSelect
              testId="work-item-start-date-select"
              placeholder={t("common.none")}
              value={getDate(issue.start_date) ?? null}
              onChange={(val) =>
                issueOperations.update(workspaceSlug, projectId, issueId, {
                  start_date: val ? renderFormattedPayloadDate(val) : null,
                })
              }
              maxDate={getDate(issue.target_date) ?? undefined}
              disabled={disabled}
              clearable
              weekStartsOn={userProfile?.start_of_the_week}
              calendarSystem={userProfile?.calendar_system}
              variant="select-ghost-md"
              showTooltip
              tooltipHeading={t("common.order_by.start_date")}
            />
          </SidebarPropertyListItem>

          <SidebarPropertyListItem icon={DueDateOutline} label={t("common.order_by.due_date")}>
            <DateSelect
              testId="work-item-due-date-select"
              placeholder={t("common.none")}
              value={getDate(issue.target_date) ?? null}
              onChange={(val) =>
                issueOperations.update(workspaceSlug, projectId, issueId, {
                  target_date: val ? renderFormattedPayloadDate(val) : null,
                })
              }
              minDate={getDate(issue.start_date) ?? undefined}
              disabled={disabled}
              clearable
              className={getIssueDueDateClassName(issue.target_date, getStateById(issue.state_id)?.group)}
              weekStartsOn={userProfile?.start_of_the_week}
              calendarSystem={userProfile?.calendar_system}
              variant="select-ghost-md"
              showTooltip
              tooltipHeading={t("common.order_by.due_date")}
            />
          </SidebarPropertyListItem>
        </IssueDetailSidebarGroup>

        {projectId && areEstimateEnabledByProjectId(projectId) && (
          <>
            <div className="w-full border-t border-subtle" />

            <IssueDetailSidebarGroup label={t("issue.estimate_and_spend")}>
              <IssueEstimateRows
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                issueId={issueId}
                primaryValue={issue.estimate_point}
                disabled={disabled}
                onPrimaryChange={(val) =>
                  issueOperations.update(workspaceSlug, projectId, issueId, { estimate_point: val })
                }
              />
            </IssueDetailSidebarGroup>
          </>
        )}

        {hasProjectStructureProperties && (
          <>
            <div className="w-full border-t border-subtle" />

            <IssueDetailSidebarGroup label={t("common.project_structure")}>
              {projectDetails?.module_view && (
                <SidebarPropertyListItem icon={ModuleOutline} label={t("common.modules")}>
                  <IssueModuleSelect
                    className="w-full grow"
                    workspaceSlug={workspaceSlug}
                    projectId={projectId}
                    issueId={issueId}
                    issueOperations={issueOperations}
                    disabled={disabled}
                  />
                </SidebarPropertyListItem>
              )}
            </IssueDetailSidebarGroup>
          </>
        )}
      </div>

      {auditRows.length > 0 && (
        <div className={cn("flex flex-col gap-1 py-6", { "opacity-60": disabled })}>
          {auditRows.map((row) => (
            <div key={row.key} className="flex items-center gap-2 rounded-sm py-1">
              <row.icon className="size-3.5 shrink-0 text-placeholder" />
              <span className="text-caption-md-regular text-placeholder">{row.text}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
});
