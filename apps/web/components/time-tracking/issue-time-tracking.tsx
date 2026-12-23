/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useState } from "react";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { Tab, Tabs, TabsList } from "@makeplane/propel/components/tabs";
import { TextAreaField } from "@makeplane/propel/components/text-area-field";
import { AddOutline, DeleteOutline, PauseOutline, PlayOutline, StopOutline } from "@makeplane/propel/icons";
import { EntityDetailWidgetSection } from "@plane/blocks/entity-detail";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TIssueWorklogItem, TIssueWorklogsResponse, TTimeTrackingDefaultView } from "@plane/types";
import { renderFormattedDate } from "@plane/utils";
// helpers
import { canDeleteTimeLog } from "@/helpers/capability-rules";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUser } from "@/hooks/store/user";
import { useProjectCapabilities } from "@/hooks/use-effective-capabilities";
import { useTimeTracking } from "@/hooks/use-time-tracking";
// components
import { formatTimerClock, TimeDialog } from "./time-dialog";
import { useStartTimer } from "./use-start-timer";
// services
import { timeTrackingService } from "@/services/time-tracking.service";

const formatDuration = (totalSeconds: number) => {
  if (totalSeconds <= 0) return "0m";
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  if (hours > 0) return minutes > 0 ? `${hours}h ${minutes}m` : `${hours}h`;
  if (minutes > 0) return seconds > 0 ? `${minutes}m ${seconds}s` : `${minutes}m`;
  return `${seconds}s`;
};

const userName = (name: string | undefined) => name || "—";

type TEntryRowProps = {
  title: string;
  subtitle?: string;
  duration: number;
  onDelete?: () => void;
};

function EntryRow(props: TEntryRowProps) {
  const { title, subtitle, duration, onDelete } = props;
  const { t } = useTranslation();

  return (
    <div className="flex min-h-8 items-center justify-between gap-3">
      <div className="flex min-w-0 items-center gap-2">
        <span className="shrink-0 text-body-xs-regular text-primary">{title}</span>
        {subtitle && <span className="truncate text-body-xs-regular text-tertiary">{subtitle}</span>}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <span className="text-body-xs-regular text-secondary">{formatDuration(duration)}</span>
        {onDelete && (
          <IconButton
            type="button"
            variant="ghost"
            size="sm"
            aria-label={t("issue.time_log.delete_entry")}
            onClick={onDelete}
            icon={<Icon icon={DeleteOutline} />}
          />
        )}
      </div>
    </div>
  );
}

type TEntryGroupProps = {
  title: string;
  total: number;
  children: React.ReactNode;
};

function EntryGroup(props: TEntryGroupProps) {
  const { title, total, children } = props;

  return (
    <div className="rounded-lg border border-subtle bg-layer-1 px-3 py-2">
      <div className="flex items-center justify-between gap-3">
        <span className="text-body-xs-medium text-primary">{title}</span>
        <span className="text-body-xs-medium text-primary">{formatDuration(total)}</span>
      </div>
      <div className="mt-1 border-t border-subtle pt-1">{children}</div>
    </div>
  );
}

type TDurationInputProps = {
  id: string;
  label: string;
  value: number;
  max: number;
  onChange: (value: number) => void;
};

function DurationInput(props: TDurationInputProps) {
  const { id, label, value, max, onChange } = props;

  return (
    <div className="flex w-20 flex-col gap-1">
      <label htmlFor={id} className="text-center text-body-xs-medium text-secondary">
        {label}
      </label>
      <InputGroup size="lg">
        <Input
          size="lg"
          id={id}
          name={id}
          type="number"
          min={0}
          max={max}
          value={value}
          onChange={(event) => onChange(Math.max(0, Math.min(max, parseInt(event.target.value, 10) || 0)))}
        />
      </InputGroup>
    </div>
  );
}

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  disabled?: boolean;
  /** The work item's identifier, which shares the header row. */
  leading?: React.ReactNode;
};

function IssueTimeTrackingSection(props: Props) {
  const { workspaceSlug, projectId, issueId, disabled = false, leading } = props;
  // translation
  const { t } = useTranslation();
  // states
  const [data, setData] = useState<TIssueWorklogsResponse | null>(null);
  const [hasLoadError, setHasLoadError] = useState(false);
  const [activeView, setActiveView] = useState<TTimeTrackingDefaultView>("grouped_by_date");
  const [isOpen, setIsOpen] = useState(false);
  const [dialog, setDialog] = useState<"manual" | "stop" | null>(null);
  const [entryToDelete, setEntryToDelete] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [hours, setHours] = useState(0);
  const [minutes, setMinutes] = useState(30);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // timers
  const { getRunningTimer, pauseTimer, stopTimer } = useTimeTracking(workspaceSlug);
  const { startTimer, switchTimerDialog } = useStartTimer(workspaceSlug);
  // permissions
  const { data: currentUser } = useUser();
  const { accessAnswer } = useProjectCapabilities(workspaceSlug, projectId);
  // derived values
  const runningTimer = getRunningTimer(issueId);
  const isRunning = Boolean(runningTimer?.is_running && !runningTimer.is_paused);
  const sessionSeconds = runningTimer?.elapsed_seconds ?? 0;
  const totalSeconds = (data?.completed_duration_seconds ?? data?.total_duration_seconds ?? 0) + sessionSeconds;

  const fetchWorklogs = useCallback(async () => {
    if (!workspaceSlug || !projectId || !issueId) return;
    try {
      const response = await timeTrackingService.getIssueWorklogs(workspaceSlug, projectId, issueId);
      setData(response);
      setHasLoadError(false);
      if (response.default_view) setActiveView(response.default_view);
    } catch {
      setHasLoadError(true);
    }
  }, [workspaceSlug, projectId, issueId]);

  useEffect(() => {
    fetchWorklogs();
    const handleTimerChange = () => {
      fetchWorklogs();
    };
    window.addEventListener("plane_timer_change", handleTimerChange);
    return () => window.removeEventListener("plane_timer_change", handleTimerChange);
  }, [fetchWorklogs]);

  /** Runs a change, then reloads the entries. Resolves to `false` when the change failed. */
  const runAction = async (action: () => Promise<unknown>) => {
    if (disabled) return false;
    try {
      setIsSubmitting(true);
      await action();
      await fetchWorklogs();
      return true;
    } catch {
      setToast({ type: "error", title: t("error"), message: t("issue.time_log.action_error") });
      return false;
    } finally {
      setIsSubmitting(false);
    }
  };

  const openDialog = (type: "manual" | "stop") => {
    setNote("");
    setHours(0);
    setMinutes(30);
    setDialog(type);
  };

  const handleStop = async () => {
    if (await runAction(() => stopTimer(projectId, issueId, note))) setDialog(null);
  };

  const handleManualLog = async () => {
    const succeeded = await runAction(async () => {
      await timeTrackingService.createIssueWorklog(workspaceSlug, projectId, issueId, {
        duration_seconds: hours * 3600 + minutes * 60,
        description: note,
      });
      window.dispatchEvent(new CustomEvent("plane_timer_change"));
    });
    if (succeeded) setDialog(null);
  };

  const handleDelete = async () => {
    if (!entryToDelete) return;
    const succeeded = await runAction(async () => {
      await timeTrackingService.deleteIssueWorklog(workspaceSlug, projectId, issueId, entryToDelete);
      window.dispatchEvent(new CustomEvent("plane_timer_change"));
    });
    if (succeeded) setEntryToDelete(null);
  };

  const deleteHandler = (log: TIssueWorklogItem) =>
    disabled || !canDeleteTimeLog(accessAnswer, log.user.id === currentUser?.id)
      ? undefined
      : () => setEntryToDelete(log.id);
  const isEmpty = !data?.intervals?.length;

  const noteField = (
    <TextAreaField
      size="lg"
      autoResize
      maxRows={6}
      name="note"
      label={t("issue.time_log.note")}
      placeholder={t("issue.time_log.note_placeholder")}
      value={note}
      onChange={(event) => setNote(event.target.value)}
    />
  );

  return (
    <div className={isOpen ? "border-b border-subtle pb-4" : undefined}>
      <EntityDetailWidgetSection
        leading={leading}
        keepActions
        className="pb-0"
        title={t("time_tracking")}
        isOpen={isOpen}
        onToggle={() => setIsOpen((previous) => !previous)}
        titleAccessory={
          <div className="flex items-center gap-3">
            <Badge variant="neutral" size="sm" label={formatDuration(totalSeconds)} />
            {runningTimer && (
              <Badge
                variant={isRunning ? "success" : "warning"}
                size="sm"
                label={`${isRunning ? t("issue.time_log.running") : t("issue.time_log.paused")} ${formatTimerClock(sessionSeconds)}`}
              />
            )}
          </div>
        }
        actions={
          !disabled ? (
            <>
              {isRunning ? (
                <Button
                  variant="secondary"
                  size="sm"
                  stretch="auto"
                  icon={<Icon icon={PauseOutline} />}
                  label={t("issue.time_log.pause")}
                  onClick={() => void runAction(() => pauseTimer(projectId, issueId))}
                />
              ) : (
                <Button
                  variant="secondary"
                  size="sm"
                  stretch="auto"
                  icon={<Icon icon={PlayOutline} />}
                  label={runningTimer ? t("issue.time_log.resume") : t("issue.time_log.start")}
                  onClick={() => void runAction(() => startTimer(projectId, issueId))}
                />
              )}
              {runningTimer && (
                <Button
                  variant="secondary"
                  size="sm"
                  stretch="auto"
                  icon={<Icon icon={StopOutline} />}
                  label={t("issue.time_log.stop")}
                  onClick={() => openDialog("stop")}
                />
              )}
              <Button
                variant="ghost"
                size="sm"
                stretch="auto"
                icon={<Icon icon={AddOutline} />}
                label={t("issue.time_log.log_time")}
                onClick={() => openDialog("manual")}
              />
            </>
          ) : undefined
        }
      >
        {hasLoadError ? (
          <p className="text-body-xs-regular text-danger-primary">{t("issue.time_log.load_error")}</p>
        ) : isEmpty ? (
          <p className="text-body-xs-regular text-tertiary">{t("issue.time_log.empty")}</p>
        ) : (
          <div className="flex flex-col gap-3">
            <div className="w-fit">
              <Tabs
                variant="contained"
                value={activeView}
                onValueChange={(value: string) => setActiveView(value as TTimeTrackingDefaultView)}
              >
                <TabsList>
                  <Tab value="grouped_by_date" label={t("issue.time_log.by_date")} />
                  <Tab value="grouped_by_user" label={t("issue.time_log.by_member")} />
                  <Tab value="timeline_intervals" label={t("issue.time_log.all_entries")} />
                </TabsList>
              </Tabs>
            </div>

            {activeView === "grouped_by_date" &&
              data?.grouped_by_date?.map((group) => (
                <EntryGroup
                  key={group.date}
                  title={renderFormattedDate(group.date) ?? group.date}
                  total={group.total_seconds}
                >
                  {group.logs.map((log) => (
                    <EntryRow
                      key={log.id}
                      title={userName(log.user?.display_name)}
                      subtitle={log.description}
                      duration={log.duration_seconds}
                      onDelete={deleteHandler(log)}
                    />
                  ))}
                </EntryGroup>
              ))}

            {activeView === "grouped_by_user" &&
              data?.grouped_by_user?.map((group) => (
                <EntryGroup
                  key={group.logs[0]?.id}
                  title={userName(group.user?.display_name)}
                  total={group.total_seconds}
                >
                  {group.logs.map((log) => (
                    <EntryRow
                      key={log.id}
                      title={log.description || t("issue.time_log.no_note")}
                      duration={log.duration_seconds}
                      onDelete={deleteHandler(log)}
                    />
                  ))}
                </EntryGroup>
              ))}

            {activeView === "timeline_intervals" && (
              <div className="rounded-lg border border-subtle bg-layer-1 px-3 py-1">
                {data?.intervals?.map((log) => (
                  <EntryRow
                    key={log.id}
                    title={userName(log.user?.display_name)}
                    subtitle={[renderFormattedDate(log.created_at), log.description].filter(Boolean).join(" · ")}
                    duration={log.duration_seconds}
                    onDelete={deleteHandler(log)}
                  />
                ))}
              </div>
            )}
          </div>
        )}
      </EntityDetailWidgetSection>

      {switchTimerDialog}

      <TimeDialog
        isOpen={dialog === "stop"}
        title={t("issue.time_log.stop_title")}
        submitLabel={t("save")}
        isSubmitting={isSubmitting}
        onClose={() => setDialog(null)}
        onSubmit={() => void handleStop()}
      >
        <div className="flex items-center justify-between gap-3">
          <span className="text-body-xs-medium text-secondary">{t("issue.time_log.session_duration")}</span>
          <span className="text-h5-medium text-primary">{formatTimerClock(sessionSeconds)}</span>
        </div>
        {noteField}
      </TimeDialog>

      <TimeDialog
        isOpen={dialog === "manual"}
        title={t("issue.time_log.manual_title")}
        submitLabel={t("save")}
        isSubmitting={isSubmitting}
        isSubmitDisabled={hours === 0 && minutes === 0}
        onClose={() => setDialog(null)}
        onSubmit={() => void handleManualLog()}
      >
        {/* a clock reads hours first, whatever the text direction */}
        <div className="flex items-end justify-center gap-2" dir="ltr">
          <DurationInput
            id="time-log-hours"
            label={t("issue.time_log.hours")}
            value={hours}
            max={24}
            onChange={setHours}
          />
          <span aria-hidden className="flex h-8 items-center text-body-md-medium text-secondary">
            :
          </span>
          <DurationInput
            id="time-log-minutes"
            label={t("issue.time_log.minutes")}
            value={minutes}
            max={59}
            onChange={setMinutes}
          />
        </div>
        {noteField}
      </TimeDialog>

      <TimeDialog
        isOpen={entryToDelete !== null}
        title={t("issue.time_log.delete_entry")}
        submitLabel={t("delete")}
        isDestructive
        isSubmitting={isSubmitting}
        onClose={() => setEntryToDelete(null)}
        onSubmit={() => void handleDelete()}
      >
        <p className="text-body-xs-regular text-secondary">{t("issue.time_log.delete_confirm")}</p>
      </TimeDialog>
    </div>
  );
}

/**
 * The time tracking row of a work item. A project that has the feature off gets none of it, only
 * the identifier that shares the row.
 */
export function IssueTimeTracking(props: Props) {
  const { getProjectById } = useProject();
  if (getProjectById(props.projectId)?.is_time_tracking_enabled !== true) return <>{props.leading}</>;
  return <IssueTimeTrackingSection {...props} />;
}
