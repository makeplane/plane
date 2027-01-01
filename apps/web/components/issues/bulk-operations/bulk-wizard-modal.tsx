/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import {
  ArchiveOutline,
  CheckDoneOutline,
  DeleteOutline,
  EditOutline,
  RightArrowOutline,
  SubscribeOutline,
  TransferWorkItemOutline,
} from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { IState, TBulkArrayMode, TBulkOperationsPayload, TIssuePriorities } from "@plane/types";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Icon } from "@makeplane/propel/components/icon";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
// hooks
import { useCycle } from "@/hooks/store/use-cycle";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useIssues } from "@/hooks/store/use-issues";
import { useLabel } from "@/hooks/store/use-label";
import { useMember } from "@/hooks/store/use-member";
import { useModule } from "@/hooks/store/use-module";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
import { useIssueStoreType } from "@/hooks/use-issue-layout-store";
// services
import { IssueService } from "@/services/issue";

export type TBulkOperationAction = "edit" | "move" | "watch" | "archive" | "delete";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  selectedIssueIds: string[];
  initialAction?: TBulkOperationAction;
  initialStep?: 1 | 2;
  onSuccess: () => void;
};

const PRIORITY_OPTIONS: Array<{ value: TIssuePriorities; label: string }> = [
  { value: "urgent", label: "Urgent" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
  { value: "none", label: "None" },
];

const ARRAY_MODE_OPTIONS: Array<{ value: TBulkArrayMode; labelKey: string }> = [
  { value: "add", labelKey: "bulk_ops.modes.add" },
  { value: "replace", labelKey: "bulk_ops.modes.replace" },
  { value: "remove", labelKey: "bulk_ops.modes.remove" },
];

const issueService = new IssueService();

function toggleIdInList(id: string, setter: React.Dispatch<React.SetStateAction<string[]>>) {
  setter((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
}

export const BulkOperationsWizardModal = observer(function BulkOperationsWizardModal(props: Props) {
  const {
    isOpen,
    onClose,
    workspaceSlug,
    projectId,
    selectedIssueIds,
    initialAction = "edit",
    initialStep = 1,
    onSuccess,
  } = props;

  const { t } = useTranslation();
  const storeType = useIssueStoreType();
  const { issues: issuesStore } = useIssues(storeType);
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getProjectStates, fetchProjectStates } = useProjectState();
  const { getProjectLabels } = useLabel();
  const { getProjectCycleIds, getCycleById } = useCycle();
  const { getProjectModuleIds, getModuleById } = useModule();
  const {
    project: { getProjectMemberIds },
    getUserDetails,
  } = useMember();
  const { joinedProjectIds, getProjectById } = useProject();
  const { allowPermissions } = useUserPermissions();

  const isProjectAdmin = allowPermissions(
    [EUserPermissions.ADMIN],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );

  // wizard state
  const [step, setStep] = useState<1 | 2 | 3>(initialStep);
  const [action, setAction] = useState<TBulkOperationAction>(initialAction);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // edit field toggles & values
  const [enableState, setEnableState] = useState(false);
  const [stateId, setStateId] = useState("");

  const [enablePriority, setEnablePriority] = useState(false);
  const [priority, setPriority] = useState<TIssuePriorities>("medium");

  const [enableAssignees, setEnableAssignees] = useState(false);
  const [assigneeIds, setAssigneeIds] = useState<string[]>([]);
  const [assigneeMode, setAssigneeMode] = useState<TBulkArrayMode>("add");

  const [enableLabels, setEnableLabels] = useState(false);
  const [labelIds, setLabelIds] = useState<string[]>([]);
  const [labelMode, setLabelMode] = useState<TBulkArrayMode>("add");

  const [enableCycle, setEnableCycle] = useState(false);
  const [cycleId, setCycleId] = useState<string>("");

  const [enableModules, setEnableModules] = useState(false);
  const [moduleIds, setModuleIds] = useState<string[]>([]);
  const [moduleMode, setModuleMode] = useState<TBulkArrayMode>("add");

  const [enableStartDate, setEnableStartDate] = useState(false);
  const [startDate, setStartDate] = useState<string>("");

  const [enableTargetDate, setEnableTargetDate] = useState(false);
  const [targetDate, setTargetDate] = useState<string>("");

  // move state
  const [targetProjectId, setTargetProjectId] = useState<string>("");
  const [targetStateId, setTargetStateId] = useState<string>("");
  const [targetProjectStates, setTargetProjectStates] = useState<IState[]>([]);
  const [isLoadingTargetStates, setIsLoadingTargetStates] = useState(false);

  // watch state
  const [watchAction, setWatchAction] = useState<"subscribe" | "unsubscribe">("subscribe");

  // Reset wizard whenever opened
  useEffect(() => {
    if (!isOpen) return;
    setStep(initialStep);
    setAction(initialAction === "delete" && !isProjectAdmin ? "edit" : initialAction);
    setEnableState(false);
    setStateId("");
    setEnablePriority(false);
    setPriority("medium");
    setEnableAssignees(false);
    setAssigneeIds([]);
    setAssigneeMode("add");
    setEnableLabels(false);
    setLabelIds([]);
    setLabelMode("add");
    setEnableCycle(false);
    setCycleId("");
    setEnableModules(false);
    setModuleIds([]);
    setModuleMode("add");
    setEnableStartDate(false);
    setStartDate("");
    setEnableTargetDate(false);
    setTargetDate("");
    setTargetProjectId("");
    setTargetStateId("");
    setTargetProjectStates([]);
    setWatchAction("subscribe");
  }, [isOpen, initialAction, initialStep, isProjectAdmin]);

  // Fetch states when targetProjectId changes in Move operation
  useEffect(() => {
    if (!isOpen || action !== "move" || !targetProjectId || !workspaceSlug) return;
    const cached = getProjectStates(targetProjectId);
    if (cached && cached.length > 0) {
      setTargetProjectStates(cached);
      const def = cached.find((s) => s.default) ?? cached[0];
      setTargetStateId(def?.id ?? "");
      return;
    }
    let cancelled = false;
    setIsLoadingTargetStates(true);
    void fetchProjectStates(workspaceSlug, targetProjectId)
      .then((states) => {
        if (cancelled) return states;
        const valid = states ?? [];
        setTargetProjectStates(valid);
        const def = valid.find((s) => s.default) ?? valid[0];
        setTargetStateId(def?.id ?? "");
        return states;
      })
      .catch(() => {
        if (!cancelled) setTargetProjectStates([]);
      })
      .finally(() => {
        if (!cancelled) setIsLoadingTargetStates(false);
      });
    return () => {
      cancelled = true;
    };
  }, [isOpen, action, targetProjectId, workspaceSlug, getProjectStates, fetchProjectStates]);

  const projectStates = useMemo(() => getProjectStates(projectId) ?? [], [getProjectStates, projectId]);
  const projectLabels = useMemo(() => getProjectLabels(projectId) ?? [], [getProjectLabels, projectId]);
  const projectCycles = useMemo(() => {
    const ids = getProjectCycleIds(projectId) ?? [];
    return ids.map((id) => getCycleById(id)).filter((c): c is NonNullable<typeof c> => Boolean(c));
  }, [getProjectCycleIds, getCycleById, projectId]);
  const projectModules = useMemo(() => {
    const ids = getProjectModuleIds(projectId) ?? [];
    return ids.map((id) => getModuleById(id)).filter((m): m is NonNullable<typeof m> => Boolean(m));
  }, [getProjectModuleIds, getModuleById, projectId]);
  const projectMembers = useMemo(() => {
    const ids = getProjectMemberIds(projectId, false) ?? [];
    return ids
      .map((id) => {
        const user = getUserDetails(id);
        if (!user) return null;
        const name = `${user.first_name ?? ""} ${user.last_name ?? ""}`.trim() || user.display_name || user.email;
        return { id, name };
      })
      .filter((u): u is { id: string; name: string } => Boolean(u));
  }, [getProjectMemberIds, getUserDetails, projectId]);

  const movableTargetProjects = useMemo(
    () =>
      joinedProjectIds
        .filter((pid) => pid !== projectId)
        .filter((pid) =>
          allowPermissions(
            [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
            EUserPermissionsLevel.PROJECT,
            workspaceSlug,
            pid
          )
        )
        .map((pid) => getProjectById(pid))
        .filter((p): p is NonNullable<typeof p> => Boolean(p)),
    [joinedProjectIds, projectId, allowPermissions, workspaceSlug, getProjectById]
  );

  const selectedIssues = useMemo(
    () =>
      selectedIssueIds.map((id) => {
        const issue = getIssueById(id);
        const proj = issue?.project_id ? getProjectById(issue.project_id) : getProjectById(projectId);
        const state = projectStates.find((s) => s.id === issue?.state_id);
        return {
          id,
          identifier: proj && issue ? `${proj.identifier}-${issue.sequence_id}` : id.slice(0, 8),
          name: issue?.name ?? id,
          stateGroup: state?.group ?? "",
        };
      }),
    [selectedIssueIds, getIssueById, getProjectById, projectId, projectStates]
  );

  const nonArchivableCount = useMemo(
    () => selectedIssues.filter((i) => i.stateGroup && !["completed", "cancelled"].includes(i.stateGroup)).length,
    [selectedIssues]
  );

  const hasAnyEditSelected =
    (enableState && !!stateId) ||
    enablePriority ||
    enableAssignees ||
    enableLabels ||
    enableCycle ||
    enableModules ||
    enableStartDate ||
    enableTargetDate;

  const canProceedFromStep2 = () => {
    if (action === "edit") return hasAnyEditSelected;
    if (action === "move") return !!targetProjectId && !!targetStateId && !isLoadingTargetStates;
    if (action === "archive") return nonArchivableCount === 0;
    if (action === "delete") return isProjectAdmin;
    return true;
  };

  const buildEditPayload = (): TBulkOperationsPayload => {
    const properties: TBulkOperationsPayload["properties"] = {};
    const modes: NonNullable<TBulkOperationsPayload["modes"]> = {};

    if (enableState && stateId) properties.state_id = stateId;
    if (enablePriority) properties.priority = priority;
    if (enableAssignees) {
      properties.assignee_ids = assigneeIds;
      modes.assignee_ids = assigneeMode;
    }
    if (enableLabels) {
      properties.label_ids = labelIds;
      modes.label_ids = labelMode;
    }
    if (enableCycle) {
      properties.cycle_id = cycleId || null;
    }
    if (enableModules) {
      properties.module_ids = moduleIds;
      modes.module_ids = moduleMode;
    }
    if (enableStartDate) {
      properties.start_date = startDate || null;
    }
    if (enableTargetDate) {
      properties.target_date = targetDate || null;
    }

    return {
      issue_ids: selectedIssueIds,
      properties,
      modes,
    };
  };

  const reviewSummaryItems = useMemo(() => {
    const items: Array<{ label: string; value: string }> = [];
    if (action === "edit") {
      if (enableState && stateId) {
        const st = projectStates.find((s) => s.id === stateId);
        items.push({ label: t("common.state"), value: st?.name ?? stateId });
      }
      if (enablePriority) {
        items.push({ label: t("common.priority"), value: priority });
      }
      if (enableAssignees) {
        const names = assigneeIds.map((id) => projectMembers.find((m) => m.id === id)?.name ?? id).join(", ");
        items.push({
          label: `${t("common.assignees")} (${t(`bulk_ops.modes.${assigneeMode}`)})`,
          value: names || t("bulk_ops.clear_value"),
        });
      }
      if (enableLabels) {
        const names = labelIds.map((id) => projectLabels.find((l) => l.id === id)?.name ?? id).join(", ");
        items.push({
          label: `${t("common.labels")} (${t(`bulk_ops.modes.${labelMode}`)})`,
          value: names || t("bulk_ops.clear_value"),
        });
      }
      if (enableCycle) {
        const cyc = projectCycles.find((c) => c.id === cycleId);
        items.push({ label: t("common.cycle"), value: cyc ? cyc.name : t("bulk_ops.clear_value") });
      }
      if (enableModules) {
        const names = moduleIds.map((id) => projectModules.find((m) => m.id === id)?.name ?? id).join(", ");
        items.push({
          label: `${t("common.modules")} (${t(`bulk_ops.modes.${moduleMode}`)})`,
          value: names || t("bulk_ops.clear_value"),
        });
      }
      if (enableStartDate) {
        items.push({ label: t("common.order_by.start_date"), value: startDate || t("bulk_ops.clear_value") });
      }
      if (enableTargetDate) {
        items.push({ label: t("common.order_by.due_date"), value: targetDate || t("bulk_ops.clear_value") });
      }
    } else if (action === "move") {
      const targetProj = movableTargetProjects.find((p) => p.id === targetProjectId);
      const targetSt = targetProjectStates.find((s) => s.id === targetStateId);
      items.push({ label: t("bulk_ops.move.target_project"), value: targetProj?.name ?? targetProjectId });
      items.push({ label: t("bulk_ops.move.target_state"), value: targetSt?.name ?? targetStateId });
    } else if (action === "watch") {
      items.push({
        label: t("bulk_ops.actions.watch"),
        value: watchAction === "subscribe" ? t("bulk_ops.watch.subscribe") : t("bulk_ops.watch.unsubscribe"),
      });
    } else if (action === "archive") {
      items.push({ label: t("bulk_ops.actions.archive"), value: `${selectedIssueIds.length} items` });
    } else if (action === "delete") {
      items.push({ label: t("bulk_ops.actions.delete"), value: `${selectedIssueIds.length} items` });
    }
    return items;
  }, [
    action,
    enableState,
    stateId,
    projectStates,
    enablePriority,
    priority,
    enableAssignees,
    assigneeIds,
    assigneeMode,
    projectMembers,
    enableLabels,
    labelIds,
    labelMode,
    projectLabels,
    enableCycle,
    cycleId,
    projectCycles,
    enableModules,
    moduleIds,
    moduleMode,
    projectModules,
    enableStartDate,
    startDate,
    enableTargetDate,
    targetDate,
    movableTargetProjects,
    targetProjectId,
    targetProjectStates,
    targetStateId,
    watchAction,
    selectedIssueIds.length,
    t,
  ]);

  const handleExecute = async () => {
    setIsSubmitting(true);
    try {
      if (action === "edit") {
        const payload = buildEditPayload();
        if ("bulkUpdateProperties" in issuesStore && typeof issuesStore.bulkUpdateProperties === "function") {
          await issuesStore.bulkUpdateProperties(workspaceSlug, projectId, payload);
        } else {
          await issueService.bulkOperations(workspaceSlug, projectId, payload);
        }
        setToast({
          type: "success",
          title: t("bulk_ops.toasts.success_title"),
          message: t("bulk_ops.toasts.edit_success", { count: selectedIssueIds.length }),
        });
      } else if (action === "move") {
        if ("bulkMoveIssues" in issuesStore && typeof issuesStore.bulkMoveIssues === "function") {
          await issuesStore.bulkMoveIssues(workspaceSlug, projectId, selectedIssueIds, targetProjectId, targetStateId);
        } else {
          await issueService.bulkMoveIssues(workspaceSlug, projectId, {
            issue_ids: selectedIssueIds,
            target_project_id: targetProjectId,
            target_state_id: targetStateId,
          });
        }
        setToast({
          type: "success",
          title: t("bulk_ops.toasts.success_title"),
          message: t("bulk_ops.toasts.move_success", { count: selectedIssueIds.length }),
        });
      } else if (action === "watch") {
        await issueService.bulkSubscribeIssues(workspaceSlug, projectId, {
          issue_ids: selectedIssueIds,
          action: watchAction,
        });
        setToast({
          type: "success",
          title: t("bulk_ops.toasts.success_title"),
          message:
            watchAction === "subscribe"
              ? t("bulk_ops.toasts.subscribe_success", { count: selectedIssueIds.length })
              : t("bulk_ops.toasts.unsubscribe_success", { count: selectedIssueIds.length }),
        });
      } else if (action === "archive") {
        if ("archiveBulkIssues" in issuesStore && typeof issuesStore.archiveBulkIssues === "function") {
          await issuesStore.archiveBulkIssues(workspaceSlug, projectId, selectedIssueIds);
        } else {
          await issueService.bulkArchiveIssues(workspaceSlug, projectId, { issue_ids: selectedIssueIds });
        }
        setToast({
          type: "success",
          title: t("bulk_ops.toasts.success_title"),
          message: t("bulk_ops.toasts.archive_success", { count: selectedIssueIds.length }),
        });
      } else if (action === "delete") {
        if ("removeBulkIssues" in issuesStore && typeof issuesStore.removeBulkIssues === "function") {
          await issuesStore.removeBulkIssues(workspaceSlug, projectId, selectedIssueIds);
        } else {
          await issueService.bulkDeleteIssues(workspaceSlug, projectId, { issue_ids: selectedIssueIds });
        }
        setToast({
          type: "success",
          title: t("bulk_ops.toasts.success_title"),
          message: t("bulk_ops.toasts.delete_success", { count: selectedIssueIds.length }),
        });
      }
      onSuccess();
      onClose();
    } catch (err: unknown) {
      const serverMsg =
        typeof err === "object" && err !== null && "error" in err && typeof err.error === "string"
          ? err.error
          : t("bulk_ops.toasts.error_message");
      setToast({
        type: "error",
        title: t("error"),
        message: serverMsg,
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const actionOptions: Array<{
    key: TBulkOperationAction;
    title: string;
    description: string;
    icon: React.ReactNode;
    disabled?: boolean;
    danger?: boolean;
  }> = [
    {
      key: "edit",
      title: t("bulk_ops.actions.edit"),
      description: t("bulk_ops.actions.edit_desc"),
      icon: <EditOutline className="size-4" />,
    },
    {
      key: "move",
      title: t("bulk_ops.actions.move"),
      description: t("bulk_ops.actions.move_desc"),
      icon: <TransferWorkItemOutline className="size-4" />,
      disabled: movableTargetProjects.length === 0,
    },
    {
      key: "watch",
      title: t("bulk_ops.actions.watch"),
      description: t("bulk_ops.actions.watch_desc"),
      icon: <SubscribeOutline className="size-4" />,
    },
    {
      key: "archive",
      title: t("bulk_ops.actions.archive"),
      description: t("bulk_ops.actions.archive_desc"),
      icon: <ArchiveOutline className="size-4" />,
    },
    {
      key: "delete",
      title: t("bulk_ops.actions.delete"),
      description: isProjectAdmin ? t("bulk_ops.actions.delete_desc") : t("bulk_ops.actions.delete_admin_only"),
      icon: <DeleteOutline className="size-4" />,
      disabled: !isProjectAdmin,
      danger: true,
    },
  ];

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open && !isSubmitting) onClose();
      }}
    >
      <DialogContent size="lg">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>
                <span>
                  {t("bulk_ops.wizard.title")} ({selectedIssueIds.length})
                </span>
              </DialogTitle>
            </DialogHeading>
          </DialogHeader>

          <DialogBody>
            <div className="flex w-full min-w-0 flex-col gap-4">
              {/* Stepper */}
              <div className="flex items-center gap-2 rounded-lg border border-subtle bg-surface-2 px-3 py-2 text-caption-sm-medium">
                {([1, 2, 3] as const).map((s, idx) => (
                  <div key={s} className="flex items-center gap-2">
                    <div
                      className={cn(
                        "flex items-center gap-1.5",
                        step === s ? "text-accent-primary" : step > s ? "text-success-primary" : "text-tertiary"
                      )}
                    >
                      <span
                        className={cn(
                          "flex size-5 items-center justify-center rounded-full border text-caption-xs-semibold",
                          step === s
                            ? "border-accent-strong bg-accent-primary/10 text-accent-primary"
                            : step > s
                              ? "border-success-strong bg-success-subtle text-success-primary"
                              : "border-subtle bg-surface-1 text-tertiary"
                        )}
                      >
                        {step > s ? <CheckDoneOutline className="size-3" /> : s}
                      </span>
                      <span>{t(`bulk_ops.wizard.step_${s}`)}</span>
                    </div>
                    {idx < 2 && <RightArrowOutline className="size-3.5 text-placeholder" />}
                  </div>
                ))}
              </div>

              {/* STEP 1: Choose operation */}
              {step === 1 && (
                <div className="flex flex-col gap-2">
                  {actionOptions.map((opt) => {
                    const isSelected = action === opt.key;
                    return (
                      <button
                        key={opt.key}
                        type="button"
                        disabled={opt.disabled}
                        onClick={() => setAction(opt.key)}
                        className={cn(
                          "flex items-start gap-3 rounded-lg border p-3 text-left transition-colors",
                          opt.disabled
                            ? "cursor-not-allowed border-subtle bg-surface-2 opacity-50"
                            : isSelected
                              ? opt.danger
                                ? "border-danger-strong bg-danger-subtle/40"
                                : "border-accent-strong bg-accent-primary/5"
                              : "border-subtle bg-surface-1 hover:bg-layer-1-hover"
                        )}
                      >
                        <div
                          className={cn(
                            "mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-md border",
                            opt.danger ? "border-danger-subtle text-danger-primary" : "border-subtle text-secondary"
                          )}
                        >
                          {opt.icon}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div
                            className={cn("text-body-sm-medium", opt.danger ? "text-danger-primary" : "text-primary")}
                          >
                            {opt.title}
                          </div>
                          <div className="text-caption-sm-regular text-tertiary">{opt.description}</div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}

              {/* STEP 2: Configure operation */}
              {step === 2 && action === "edit" && (
                <div className="flex max-h-[380px] flex-col gap-3 overflow-y-auto pr-1">
                  {/* State */}
                  <div className="rounded-lg border border-subtle bg-surface-1 p-3">
                    <label className="flex cursor-pointer items-center gap-2 text-body-xs-medium text-primary">
                      <input
                        type="checkbox"
                        checked={enableState}
                        onChange={(e) => {
                          setEnableState(e.target.checked);
                          if (e.target.checked && !stateId && projectStates[0]) setStateId(projectStates[0].id);
                        }}
                        className="accent-accent-primary size-3.5"
                      />
                      <span>{t("common.state")}</span>
                    </label>
                    {enableState && (
                      <select
                        value={stateId}
                        onChange={(e) => setStateId(e.target.value)}
                        className="mt-2 h-9 w-full rounded-md border border-subtle bg-surface-2 px-2.5 text-body-xs-regular text-primary"
                      >
                        {projectStates.map((st) => (
                          <option key={st.id} value={st.id}>
                            {st.name}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>

                  {/* Priority */}
                  <div className="rounded-lg border border-subtle bg-surface-1 p-3">
                    <label className="flex cursor-pointer items-center gap-2 text-body-xs-medium text-primary">
                      <input
                        type="checkbox"
                        checked={enablePriority}
                        onChange={(e) => setEnablePriority(e.target.checked)}
                        className="accent-accent-primary size-3.5"
                      />
                      <span>{t("common.priority")}</span>
                    </label>
                    {enablePriority && (
                      <select
                        value={priority}
                        onChange={(e) => setPriority(e.target.value as TIssuePriorities)}
                        className="mt-2 h-9 w-full rounded-md border border-subtle bg-surface-2 px-2.5 text-body-xs-regular text-primary"
                      >
                        {PRIORITY_OPTIONS.map((p) => (
                          <option key={p.value} value={p.value}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>

                  {/* Assignees */}
                  <div className="rounded-lg border border-subtle bg-surface-1 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <label className="flex cursor-pointer items-center gap-2 text-body-xs-medium text-primary">
                        <input
                          type="checkbox"
                          checked={enableAssignees}
                          onChange={(e) => setEnableAssignees(e.target.checked)}
                          className="accent-accent-primary size-3.5"
                        />
                        <span>{t("common.assignees")}</span>
                      </label>
                      {enableAssignees && (
                        <select
                          value={assigneeMode}
                          onChange={(e) => setAssigneeMode(e.target.value as TBulkArrayMode)}
                          className="h-7 rounded border border-subtle bg-surface-2 px-2 text-caption-sm-regular text-secondary"
                        >
                          {ARRAY_MODE_OPTIONS.map((m) => (
                            <option key={m.value} value={m.value}>
                              {t(m.labelKey)}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                    {enableAssignees && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {projectMembers.map((member) => {
                          const active = assigneeIds.includes(member.id);
                          return (
                            <button
                              key={member.id}
                              type="button"
                              onClick={() => toggleIdInList(member.id, setAssigneeIds)}
                              className={cn(
                                "rounded-full border px-2.5 py-0.5 text-caption-sm-medium",
                                active
                                  ? "border-accent-strong bg-accent-primary/10 text-accent-primary"
                                  : "border-subtle bg-surface-2 text-secondary"
                              )}
                            >
                              {member.name}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {/* Labels */}
                  <div className="rounded-lg border border-subtle bg-surface-1 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <label className="flex cursor-pointer items-center gap-2 text-body-xs-medium text-primary">
                        <input
                          type="checkbox"
                          checked={enableLabels}
                          onChange={(e) => setEnableLabels(e.target.checked)}
                          className="accent-accent-primary size-3.5"
                        />
                        <span>{t("common.labels")}</span>
                      </label>
                      {enableLabels && (
                        <select
                          value={labelMode}
                          onChange={(e) => setLabelMode(e.target.value as TBulkArrayMode)}
                          className="h-7 rounded border border-subtle bg-surface-2 px-2 text-caption-sm-regular text-secondary"
                        >
                          {ARRAY_MODE_OPTIONS.map((m) => (
                            <option key={m.value} value={m.value}>
                              {t(m.labelKey)}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                    {enableLabels && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {projectLabels.length === 0 ? (
                          <span className="text-caption-sm-regular text-tertiary">{t("bulk_ops.no_options")}</span>
                        ) : (
                          projectLabels.map((lbl) => {
                            const active = labelIds.includes(lbl.id);
                            return (
                              <button
                                key={lbl.id}
                                type="button"
                                onClick={() => toggleIdInList(lbl.id, setLabelIds)}
                                className={cn(
                                  "flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-caption-sm-medium",
                                  active
                                    ? "border-accent-strong bg-accent-primary/10 text-accent-primary"
                                    : "border-subtle bg-surface-2 text-secondary"
                                )}
                              >
                                <span
                                  className="size-2 rounded-full"
                                  style={{ backgroundColor: lbl.color || "#64748b" }}
                                />
                                <span>{lbl.name}</span>
                              </button>
                            );
                          })
                        )}
                      </div>
                    )}
                  </div>

                  {/* Cycle */}
                  <div className="rounded-lg border border-subtle bg-surface-1 p-3">
                    <label className="flex cursor-pointer items-center gap-2 text-body-xs-medium text-primary">
                      <input
                        type="checkbox"
                        checked={enableCycle}
                        onChange={(e) => setEnableCycle(e.target.checked)}
                        className="accent-accent-primary size-3.5"
                      />
                      <span>{t("common.cycle")}</span>
                    </label>
                    {enableCycle && (
                      <select
                        value={cycleId}
                        onChange={(e) => setCycleId(e.target.value)}
                        className="mt-2 h-9 w-full rounded-md border border-subtle bg-surface-2 px-2.5 text-body-xs-regular text-primary"
                      >
                        <option value="">{t("bulk_ops.clear_value")}</option>
                        {projectCycles.map((cyc) => (
                          <option key={cyc.id} value={cyc.id}>
                            {cyc.name}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>

                  {/* Modules */}
                  <div className="rounded-lg border border-subtle bg-surface-1 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <label className="flex cursor-pointer items-center gap-2 text-body-xs-medium text-primary">
                        <input
                          type="checkbox"
                          checked={enableModules}
                          onChange={(e) => setEnableModules(e.target.checked)}
                          className="accent-accent-primary size-3.5"
                        />
                        <span>{t("common.modules")}</span>
                      </label>
                      {enableModules && (
                        <select
                          value={moduleMode}
                          onChange={(e) => setModuleMode(e.target.value as TBulkArrayMode)}
                          className="h-7 rounded border border-subtle bg-surface-2 px-2 text-caption-sm-regular text-secondary"
                        >
                          {ARRAY_MODE_OPTIONS.map((m) => (
                            <option key={m.value} value={m.value}>
                              {t(m.labelKey)}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                    {enableModules && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {projectModules.length === 0 ? (
                          <span className="text-caption-sm-regular text-tertiary">{t("bulk_ops.no_options")}</span>
                        ) : (
                          projectModules.map((mod) => {
                            const active = moduleIds.includes(mod.id);
                            return (
                              <button
                                key={mod.id}
                                type="button"
                                onClick={() => toggleIdInList(mod.id, setModuleIds)}
                                className={cn(
                                  "rounded-full border px-2.5 py-0.5 text-caption-sm-medium",
                                  active
                                    ? "border-accent-strong bg-accent-primary/10 text-accent-primary"
                                    : "border-subtle bg-surface-2 text-secondary"
                                )}
                              >
                                {mod.name}
                              </button>
                            );
                          })
                        )}
                      </div>
                    )}
                  </div>

                  {/* Dates */}
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="rounded-lg border border-subtle bg-surface-1 p-3">
                      <label className="flex cursor-pointer items-center gap-2 text-body-xs-medium text-primary">
                        <input
                          type="checkbox"
                          checked={enableStartDate}
                          onChange={(e) => setEnableStartDate(e.target.checked)}
                          className="accent-accent-primary size-3.5"
                        />
                        <span>{t("common.order_by.start_date")}</span>
                      </label>
                      {enableStartDate && (
                        <input
                          type="date"
                          value={startDate}
                          onChange={(e) => setStartDate(e.target.value)}
                          className="mt-2 h-9 w-full rounded-md border border-subtle bg-surface-2 px-2.5 text-body-xs-regular text-primary"
                        />
                      )}
                    </div>

                    <div className="rounded-lg border border-subtle bg-surface-1 p-3">
                      <label className="flex cursor-pointer items-center gap-2 text-body-xs-medium text-primary">
                        <input
                          type="checkbox"
                          checked={enableTargetDate}
                          onChange={(e) => setEnableTargetDate(e.target.checked)}
                          className="accent-accent-primary size-3.5"
                        />
                        <span>{t("common.order_by.due_date")}</span>
                      </label>
                      {enableTargetDate && (
                        <input
                          type="date"
                          value={targetDate}
                          onChange={(e) => setTargetDate(e.target.value)}
                          className="mt-2 h-9 w-full rounded-md border border-subtle bg-surface-2 px-2.5 text-body-xs-regular text-primary"
                        />
                      )}
                    </div>
                  </div>
                </div>
              )}

              {step === 2 && action === "move" && (
                <div className="flex flex-col gap-3">
                  <div className="flex flex-col gap-1.5">
                    <span className="text-caption-sm-medium text-secondary">{t("bulk_ops.move.target_project")}</span>
                    <select
                      value={targetProjectId}
                      onChange={(e) => setTargetProjectId(e.target.value)}
                      className="h-9 w-full rounded-md border border-subtle bg-surface-1 px-2.5 text-body-xs-regular text-primary"
                    >
                      <option value="">{t("bulk_ops.move.select_project")}</option>
                      {movableTargetProjects.map((proj) => (
                        <option key={proj.id} value={proj.id}>
                          {proj.name} ({proj.identifier})
                        </option>
                      ))}
                    </select>
                  </div>

                  {targetProjectId && (
                    <div className="flex flex-col gap-1.5">
                      <span className="text-caption-sm-medium text-secondary">{t("bulk_ops.move.target_state")}</span>
                      <select
                        value={targetStateId}
                        disabled={isLoadingTargetStates}
                        onChange={(e) => setTargetStateId(e.target.value)}
                        className="h-9 w-full rounded-md border border-subtle bg-surface-1 px-2.5 text-body-xs-regular text-primary"
                      >
                        {targetProjectStates.map((st) => (
                          <option key={st.id} value={st.id}>
                            {st.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  <p className="rounded-md border border-subtle bg-surface-2 p-2.5 text-caption-sm-regular text-tertiary">
                    {t("bulk_ops.move.notice")}
                  </p>
                </div>
              )}

              {step === 2 && action === "watch" && (
                <div className="flex flex-col gap-2">
                  {(["subscribe", "unsubscribe"] as const).map((opt) => (
                    <button
                      key={opt}
                      type="button"
                      onClick={() => setWatchAction(opt)}
                      className={cn(
                        "rounded-lg border p-3 text-left text-body-xs-medium transition-colors",
                        watchAction === opt
                          ? "border-accent-strong bg-accent-primary/10 text-accent-primary"
                          : "border-subtle bg-surface-1 text-primary hover:bg-layer-1-hover"
                      )}
                    >
                      {opt === "subscribe" ? t("bulk_ops.watch.subscribe") : t("bulk_ops.watch.unsubscribe")}
                    </button>
                  ))}
                </div>
              )}

              {step === 2 && action === "archive" && (
                <div className="flex flex-col gap-2 rounded-lg border border-subtle bg-surface-2 p-3 text-body-xs-regular text-secondary">
                  <p>{t("bulk_ops.archive.notice")}</p>
                  {nonArchivableCount > 0 && (
                    <p className="font-medium text-danger-primary">
                      {t("bulk_ops.archive.invalid_state_warning", { count: nonArchivableCount })}
                    </p>
                  )}
                </div>
              )}

              {step === 2 && action === "delete" && (
                <div className="rounded-lg border border-danger-subtle bg-danger-subtle/30 p-3 text-body-xs-regular text-danger-primary">
                  {t("bulk_ops.delete.warning", { count: selectedIssueIds.length })}
                </div>
              )}

              {/* STEP 3: Review & Confirm */}
              {step === 3 && (
                <div className="flex flex-col gap-3">
                  <div className="rounded-lg border border-subtle bg-surface-2 p-3">
                    <div className="mb-2 text-caption-sm-semibold text-secondary">
                      {t("bulk_ops.review.changes_heading")}
                    </div>
                    <div className="flex flex-col gap-1.5">
                      {reviewSummaryItems.map((item) => (
                        <div
                          key={item.label}
                          className="flex items-center justify-between gap-4 text-caption-sm-regular"
                        >
                          <span className="text-tertiary">{item.label}</span>
                          <span className="truncate font-medium text-primary">{item.value}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="overflow-hidden rounded-lg border border-subtle bg-surface-1">
                    <div className="border-b border-subtle bg-surface-2 px-3 py-2 text-caption-sm-semibold text-secondary">
                      {t("bulk_ops.review.affected_items", { count: selectedIssues.length })}
                    </div>
                    <div className="max-h-48 divide-y divide-subtle overflow-y-auto">
                      {selectedIssues.map((item) => (
                        <div key={item.id} className="flex items-center gap-2 px-3 py-1.5 text-caption-sm-regular">
                          <span className="font-mono shrink-0 text-tertiary">{item.identifier}</span>
                          <span className="truncate text-primary">{item.name}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </DialogBody>
        </DialogMain>

        <DialogActions>
          {step > 1 && (
            <Button
              variant="ghost"
              size="md"
              stretch="auto"
              type="button"
              label={t("back")}
              onClick={() => setStep((prev) => (prev === 3 ? 2 : 1))}
              disabled={isSubmitting}
            />
          )}
          <Button
            variant="ghost"
            size="md"
            stretch="auto"
            type="button"
            label={t("cancel")}
            onClick={onClose}
            disabled={isSubmitting}
          />
          {step === 1 && (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              type="button"
              label={t("next")}
              icon={<Icon icon={<RightArrowOutline className="size-4" />} />}
              iconPosition="end"
              onClick={() => setStep(2)}
            />
          )}
          {step === 2 && (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              type="button"
              label={t("next")}
              icon={<Icon icon={<RightArrowOutline className="size-4" />} />}
              iconPosition="end"
              disabled={!canProceedFromStep2()}
              onClick={() => setStep(3)}
            />
          )}
          {step === 3 && (
            <Button
              variant={action === "delete" ? "danger" : "primary"}
              size="md"
              stretch="auto"
              type="button"
              loading={isSubmitting}
              label={isSubmitting ? t("bulk_ops.wizard.executing") : t("bulk_ops.wizard.confirm")}
              onClick={() => {
                void handleExecute();
              }}
            />
          )}
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
});
