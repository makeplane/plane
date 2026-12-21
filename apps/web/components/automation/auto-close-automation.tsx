/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { StateOutline } from "@makeplane/propel/icons";
// plane imports
import { PROJECT_AUTOMATION_MONTHS, EUserPermissions, EUserPermissionsLevel, EIconSize } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { StateGroupIcon } from "@plane/blocks/icons";
import type { IProject, IState } from "@plane/types";
import { cn } from "@plane/utils";
import { Switch } from "@makeplane/propel/components/switch";
import { Select } from "@plane/blocks/select";
import { Loader } from "@plane/blocks/skeleton";
import { SelectMonthModal } from "@/components/automation";
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
// services
import { WorkflowSettingsService } from "@/services/workflow-settings.service";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { AutomationPanel, AutomationPanelRow } from "./automation-panel";
import { getEffectiveAutoCloseMonths } from "./auto-close-status";

type Props = {
  handleChange: (formData: Partial<IProject>) => Promise<void>;
};

const CUSTOMIZE_TIME_RANGE = "customize-time-range";
const INHERIT_WORKSPACE = "inherit-workspace";

type TAutomationMonthOption = {
  id: string;
  label: string;
};

const workflowSettingsService = new WorkflowSettingsService();

export const AutoCloseAutomation = observer(function AutoCloseAutomation(props: Props) {
  const { handleChange } = props;
  // router
  const { workspaceSlug } = useParams();
  // states
  const [monthModal, setmonthModal] = useState(false);
  // store hooks
  const { currentProjectDetails } = useProject();
  const { projectStates } = useProjectState();
  const { allowPermissions } = useUserPermissions();
  const { t } = useTranslation();

  // The workspace's auto-close period, which a project with a null period inherits. A failed
  // read (for example, the workflow feature is not in the plan) counts as no period.
  const { data: workflowSettings } = useSWR(
    workspaceSlug ? `workflow-settings-${workspaceSlug}` : null,
    () => workflowSettingsService.list(workspaceSlug.toString()),
    { shouldRetryOnError: false }
  );
  const inheritedMonths = Number(workflowSettings?.find((item) => item.key === "auto_close")?.value ?? 0);

  // const stateGroups = projectStateStore.groupedProjectStates ?? undefined;

  const options = (projectStates ?? []).filter((state) => state.group === "cancelled");

  const multipleOptions = (options ?? []).length > 1;

  const defaultState = projectStates?.find((s) => s.group === "cancelled")?.id || null;

  const selectedOption = projectStates?.find((s) => s.id === (currentProjectDetails?.default_state ?? defaultState));
  const currentDefaultState = projectStates?.find((s) => s.id === defaultState);
  // The trigger falls back to the project's own cancelled state when nothing is stored yet.
  const triggerState = selectedOption ?? currentDefaultState;

  // `close_in` is not constrained to the presets — the "Customize time range" modal writes any
  // month count — and `Select` names its trigger from the option list, so a value outside the
  // presets has to join the list or the trigger reads empty. `null` means "inherit", which has
  // its own option instead of a month count.
  const closeIn = currentProjectDetails?.close_in;
  const monthOptions = useMemo<TAutomationMonthOption[]>(() => {
    const months = PROJECT_AUTOMATION_MONTHS.map((month) => month.value);
    if (typeof closeIn === "number" && !months.includes(closeIn)) months.push(closeIn);
    months.sort((a, b) => a - b);
    return [
      { id: INHERIT_WORKSPACE, label: t("project_settings.automations.auto-close.inherit_workspace") },
      ...months.map((month) => ({
        id: String(month),
        label: t("workspace_projects.common.months_count", { months: month }),
      })),
      // The last row opens the custom range modal instead of setting a value.
      { id: CUSTOMIZE_TIME_RANGE, label: t("common.customize_time_range") },
    ];
  }, [t, closeIn]);
  const selectedMonthId = closeIn === null ? INHERIT_WORKSPACE : String(closeIn);
  const selectedMonthOption = monthOptions.find((option) => option.id === selectedMonthId) ?? null;

  const initialValues: Partial<IProject> = {
    close_in: 1,
    default_state: defaultState,
  };

  const isAdmin = allowPermissions(
    [EUserPermissions.ADMIN],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug?.toString(),
    currentProjectDetails?.id
  );

  // A null period shows the workspace's period, so the switch matches what the task will do.
  const autoCloseStatus = useMemo(
    () => getEffectiveAutoCloseMonths(closeIn, inheritedMonths) > 0,
    [closeIn, inheritedMonths]
  );

  return (
    <>
      <SelectMonthModal
        type="auto-close"
        initialValues={initialValues}
        isOpen={monthModal}
        handleClose={() => setmonthModal(false)}
        handleChange={handleChange}
      />
      <div>
        <SettingsBoxedControlItem
          title={t("project_settings.automations.auto-close.title")}
          description={t("project_settings.automations.auto-close.description")}
          className={cn({ "rounded-b-none": autoCloseStatus })}
          control={
            <Switch
              size="md"
              checked={autoCloseStatus}
              onCheckedChange={() => {
                if (autoCloseStatus) {
                  // an explicit 0 is "off" for this project, even when the workspace sets a period
                  void handleChange({ close_in: 0, default_state: null });
                } else {
                  void handleChange({ close_in: 1, default_state: defaultState });
                }
              }}
              disabled={!isAdmin}
              aria-label={t("project_settings.automations.auto-close.title")}
            />
          }
        />
        {currentProjectDetails ? (
          <AutomationPanel isOpen={autoCloseStatus}>
            <AutomationPanelRow label={t("project_settings.automations.auto-close.duration")}>
              <Select<TAutomationMonthOption>
                getValues={() => monthOptions}
                value={selectedMonthOption}
                onChange={(id) => {
                  if (id === INHERIT_WORKSPACE) {
                    void handleChange({ close_in: null });
                    return;
                  }
                  if (id === CUSTOMIZE_TIME_RANGE) {
                    setmonthModal(true);
                    return;
                  }
                  void handleChange({ close_in: Number(id) });
                }}
                getOptionValue={(option) => option.id}
                getOptionLabel={(option) => option.label}
                showSearch={false}
                pinSelected={false}
                disabled={!isAdmin}
              >
                <Select.Trigger variant="select-md" disabled={!isAdmin}>
                  <Select.Value />
                </Select.Trigger>
              </Select>
            </AutomationPanelRow>
            <AutomationPanelRow label={t("project_settings.automations.auto-close.auto_close_status")}>
              <Select<IState>
                getValues={() => options}
                value={selectedOption ?? null}
                onChange={(val) => void handleChange({ default_state: val })}
                disabled={!multipleOptions}
                getOptionValue={(state) => state.id}
                getOptionLabel={(state) => state.name}
                getOptionIcon={(state) => (
                  <StateGroupIcon stateGroup={state.group} color={state.color} size={EIconSize.LG} />
                )}
                pinSelected={false}
                placeholder={t("state")}
              >
                <Select.Trigger variant="select-md">
                  {triggerState ? (
                    <>
                      <StateGroupIcon stateGroup={triggerState.group} color={triggerState.color} size={EIconSize.LG} />
                      <span className="grow truncate">{triggerState.name}</span>
                    </>
                  ) : (
                    <>
                      <StateOutline className="h-3.5 w-3.5 text-secondary" />
                      <span className="grow truncate text-secondary">{t("state")}</span>
                    </>
                  )}
                </Select.Trigger>
              </Select>
            </AutomationPanelRow>
          </AutomationPanel>
        ) : (
          <Loader className="mt-2">
            <Loader.Item height="50px" />
          </Loader>
        )}
      </div>
    </>
  );
});
