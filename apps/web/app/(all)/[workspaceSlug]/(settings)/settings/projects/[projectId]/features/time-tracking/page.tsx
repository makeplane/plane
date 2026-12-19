/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import { Checkbox } from "@makeplane/propel/components/checkbox";
import { Input } from "@makeplane/propel/components/input";
import { Switch } from "@makeplane/propel/components/switch";
import type { TProjectTimeTrackingSetting, TTimeTrackingDefaultView } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { RadioInput } from "@/components/estimates/radio-select";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { useMember } from "@/hooks/store/use-member";
import { timeTrackingService } from "@/services/time-tracking.service";
import { FeaturesTimeTrackingProjectSettingsHeader } from "./header";

type Props = {
  params?: {
    workspaceSlug?: string;
    projectId?: string;
  };
};

const SUB_PANEL_CLASSNAME = "flex w-full flex-col gap-3 rounded-lg border border-subtle bg-layer-2 px-4 py-3";

const DEFAULT_VIEW_OPTIONS: { key: TTimeTrackingDefaultView; titleKey: string; descriptionKey: string }[] = [
  {
    key: "grouped_by_date",
    titleKey: "project_settings.features.time_tracking.page.view_by_date_title",
    descriptionKey: "project_settings.features.time_tracking.page.view_by_date_description",
  },
  {
    key: "grouped_by_user",
    titleKey: "project_settings.features.time_tracking.page.view_by_user_title",
    descriptionKey: "project_settings.features.time_tracking.page.view_by_user_description",
  },
  {
    key: "timeline_intervals",
    titleKey: "project_settings.features.time_tracking.page.view_timeline_title",
    descriptionKey: "project_settings.features.time_tracking.page.view_timeline_description",
  },
];

function FeaturesTimeTrackingSettingsPage({ params }: Props) {
  const routerParams = useParams();
  const workspaceSlug = (params?.workspaceSlug || routerParams?.workspaceSlug || "") as string;
  const projectId = (params?.projectId || routerParams?.projectId || "") as string;

  // translation
  const { t } = useTranslation();
  // keeps the data loader stable: `t` changes identity between renders
  const tRef = useRef(t);
  tRef.current = t;
  // store hooks
  const { currentProjectDetails, updateProject } = useProject();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const {
    project: { getProjectMemberIds, fetchProjectMembers },
    getUserDetails,
  } = useMember();

  // states
  const [settings, setSettings] = useState<TProjectTimeTrackingSetting | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const canPerformProjectAdminActions = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT);

  // Load project members and settings
  const loadData = useCallback(async () => {
    if (!workspaceSlug || !projectId) return;
    try {
      setIsLoading(true);
      await fetchProjectMembers(workspaceSlug, projectId);
      const res = await timeTrackingService.getTimeTrackingSettings(workspaceSlug, projectId);
      setSettings(res);
    } catch (err: any) {
      setToast({
        type: "error",
        title: tRef.current("project_settings.features.time_tracking.page.toast_error"),
        message: err?.error || tRef.current("project_settings.features.time_tracking.page.load_failed"),
      });
    } finally {
      setIsLoading(false);
    }
  }, [workspaceSlug, projectId, fetchProjectMembers]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleUpdate = async (fields: Partial<TProjectTimeTrackingSetting>) => {
    if (!settings) return;
    try {
      const updated = await timeTrackingService.updateTimeTrackingSettings(workspaceSlug, projectId, fields);
      setSettings(updated);
      if ("is_enabled" in fields) {
        updateProject(workspaceSlug, projectId, {
          is_time_tracking_enabled: fields.is_enabled,
        });
      }
      setToast({
        type: "success",
        title: t("project_settings.features.time_tracking.page.toast_success"),
        message: t("project_settings.features.time_tracking.page.saved"),
      });
    } catch (err: any) {
      setToast({
        type: "error",
        title: t("project_settings.features.time_tracking.page.toast_error"),
        message: err?.error || t("project_settings.features.time_tracking.page.save_failed"),
      });
    }
  };

  const projectMemberIds = getProjectMemberIds(projectId, false) || [];

  if (workspaceUserInfo && !canPerformProjectAdminActions) {
    return <NotAuthorizedView section="settings" isProjectView className="h-auto" />;
  }

  const pageTitle = currentProjectDetails?.name
    ? `${currentProjectDetails.name} settings - ${t("project_settings.features.time_tracking.short_title")}`
    : undefined;

  return (
    <SettingsContentWrapper header={<FeaturesTimeTrackingProjectSettingsHeader />}>
      <PageHead title={pageTitle} />
      <section className="w-full">
        <SettingsHeading
          title={t("project_settings.features.time_tracking.page.heading_title")}
          description={t("project_settings.features.time_tracking.page.heading_description")}
        />

        {isLoading ? (
          <div className="mt-7 text-body-xs-regular text-tertiary">
            {t("project_settings.features.time_tracking.page.loading")}
          </div>
        ) : settings ? (
          <div className="mt-7 flex flex-col gap-4">
            {/* 1. Main enable toggle */}
            <SettingsBoxedControlItem
              title={t("project_settings.features.time_tracking.page.enable_title")}
              description={t("project_settings.features.time_tracking.page.enable_description")}
              control={
                <Switch
                  size="sm"
                  checked={settings.is_enabled}
                  onCheckedChange={(checked) => handleUpdate({ is_enabled: checked })}
                  aria-label={t("project_settings.features.time_tracking.page.enable_title")}
                />
              }
            />

            {settings.is_enabled && (
              <>
                {/* 2. Break announcements / focus intervals */}
                <SettingsBoxedControlItem
                  title={t("project_settings.features.time_tracking.page.breaks_title")}
                  description={t("project_settings.features.time_tracking.page.breaks_description")}
                  control={
                    <Switch
                      size="sm"
                      checked={settings.breaks_enabled}
                      onCheckedChange={(checked) => handleUpdate({ breaks_enabled: checked })}
                      aria-label={t("project_settings.features.time_tracking.page.breaks_aria")}
                    />
                  }
                />

                {settings.breaks_enabled && (
                  <div className={cn(SUB_PANEL_CLASSNAME, "sm:grid sm:grid-cols-2 sm:gap-4")}>
                    <div className="flex flex-col gap-1.5">
                      <label htmlFor="focus-duration" className="text-body-xs-medium text-secondary">
                        {t("project_settings.features.time_tracking.page.focus_label")}
                      </label>
                      <Input
                        id="focus-duration"
                        size="lg"
                        type="number"
                        min="1"
                        max="180"
                        value={settings.focus_duration_minutes}
                        onChange={(e) =>
                          setSettings({
                            ...settings,
                            focus_duration_minutes: Number(e.target.value) || 15,
                          })
                        }
                        onBlur={() =>
                          handleUpdate({
                            focus_duration_minutes: settings.focus_duration_minutes,
                          })
                        }
                      />
                      <span className="text-caption-md-regular text-tertiary">
                        {t("project_settings.features.time_tracking.page.focus_example")}
                      </span>
                    </div>

                    <div className="flex flex-col gap-1.5">
                      <label htmlFor="break-duration" className="text-body-xs-medium text-secondary">
                        {t("project_settings.features.time_tracking.page.break_label")}
                      </label>
                      <Input
                        id="break-duration"
                        size="lg"
                        type="number"
                        min="1"
                        max="60"
                        value={settings.break_duration_minutes}
                        onChange={(e) =>
                          setSettings({
                            ...settings,
                            break_duration_minutes: Number(e.target.value) || 5,
                          })
                        }
                        onBlur={() =>
                          handleUpdate({
                            break_duration_minutes: settings.break_duration_minutes,
                          })
                        }
                      />
                      <span className="text-caption-md-regular text-tertiary">
                        {t("project_settings.features.time_tracking.page.break_example")}
                      </span>
                    </div>
                  </div>
                )}

                {/* 3. Logging permissions */}
                <div className={SUB_PANEL_CLASSNAME}>
                  <div className="flex flex-col gap-1">
                    <h4 className="text-body-sm-medium text-primary">
                      {t("project_settings.features.time_tracking.page.permission_title")}
                    </h4>
                    <p className="text-caption-md-regular text-tertiary">
                      {t("project_settings.features.time_tracking.page.permission_description")}
                    </p>
                  </div>

                  <RadioInput
                    name="logging_permission"
                    ariaLabel={t("project_settings.features.time_tracking.page.permission_aria")}
                    vertical
                    selected={settings.logging_permission}
                    onChange={(value) =>
                      handleUpdate({ logging_permission: value as TProjectTimeTrackingSetting["logging_permission"] })
                    }
                    options={[
                      { value: "all_members", label: t("project_settings.features.time_tracking.page.permission_all") },
                      {
                        value: "assignee_only",
                        label: t("project_settings.features.time_tracking.page.permission_assignee"),
                      },
                      {
                        value: "custom_members",
                        label: t("project_settings.features.time_tracking.page.permission_custom"),
                      },
                    ]}
                  />

                  {settings.logging_permission === "custom_members" && (
                    <div className="grid grid-cols-1 gap-2 border-t border-subtle pt-3 sm:grid-cols-2">
                      {projectMemberIds.map((memberId) => {
                        const user = getUserDetails(memberId);
                        const isAllowed = settings.custom_allowed_members.includes(memberId);
                        return (
                          <Checkbox
                            key={memberId}
                            label={user?.display_name || user?.email || memberId}
                            stretch="full"
                            checked={isAllowed}
                            onCheckedChange={(checked) => {
                              const newMembers = checked
                                ? [...settings.custom_allowed_members, memberId]
                                : settings.custom_allowed_members.filter((id) => id !== memberId);
                              handleUpdate({ custom_allowed_members: newMembers });
                            }}
                          />
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* 4. Default report view */}
                <div className={SUB_PANEL_CLASSNAME}>
                  <div className="flex flex-col gap-1">
                    <h4 className="text-body-sm-medium text-primary">
                      {t("project_settings.features.time_tracking.page.view_title")}
                    </h4>
                    <p className="text-caption-md-regular text-tertiary">
                      {t("project_settings.features.time_tracking.page.view_description")}
                    </p>
                  </div>

                  <RadioInput
                    name="default_view"
                    ariaLabel={t("project_settings.features.time_tracking.page.view_aria")}
                    vertical
                    selected={settings.default_view}
                    onChange={(value) => handleUpdate({ default_view: value as TTimeTrackingDefaultView })}
                    options={DEFAULT_VIEW_OPTIONS.map((option) => ({
                      value: option.key,
                      label: (
                        <div className="flex flex-col">
                          <span className="text-body-xs-medium text-primary">{t(option.titleKey)}</span>
                          <span className="text-caption-md-regular text-tertiary">{t(option.descriptionKey)}</span>
                        </div>
                      ),
                    }))}
                  />
                </div>
              </>
            )}
          </div>
        ) : null}
      </section>
    </SettingsContentWrapper>
  );
}

export default observer(FeaturesTimeTrackingSettingsPage);
