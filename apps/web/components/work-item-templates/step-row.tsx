/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { combine } from "@atlaskit/pragmatic-drag-and-drop/combine";
import { draggable, dropTargetForElements } from "@atlaskit/pragmatic-drag-and-drop/element/adapter";
import { attachClosestEdge, extractClosestEdge } from "@atlaskit/pragmatic-drag-and-drop-hitbox/closest-edge";
import { observer } from "mobx-react";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Input } from "@makeplane/propel/components/input";
import { InputGroup } from "@makeplane/propel/elements/input";
import { NumberField } from "@makeplane/propel/components/number-field";
import { AddOutline, AlignLeftOutline, DeleteOutline, MinusOutline } from "@makeplane/propel/icons";
// plane imports
import { DragHandle, DropIndicator } from "@plane/blocks/common";
import { useTranslation } from "@plane/i18n";
import { cn, isEmptyHtmlString } from "@plane/utils";
// components
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { PrioritySelect } from "@/components/dropdowns/priority/priority-select";
import { RichTextEditor } from "@/components/editor/rich-text";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
// services
import { WorkspaceService } from "@/services/workspace.service";
// local imports
import type { TStepDraft } from "./helper";
import { MAX_DAYS } from "./helper";

const workspaceService = new WorkspaceService();
const DRAG_TYPE = "work-item-template-step";

/** Columns shared by the rows and their heading. */
export const STEP_GRID =
  "grid grid-cols-[1.25rem_1.25rem_minmax(12rem,1fr)_10rem_8.5rem_7rem_7rem_4rem] items-center gap-2";

type TDaysProps = {
  label: string;
  value: number | null;
  min: number;
  disabled: boolean;
  onChange: (value: number | null) => void;
};

function DaysField({ label, value, min, disabled, onChange }: TDaysProps) {
  const { t } = useTranslation();
  return (
    <NumberField
      size="md"
      aria-label={label}
      value={value}
      min={min}
      max={MAX_DAYS}
      step={1}
      format={{ maximumFractionDigits: 0, useGrouping: false }}
      disabled={disabled}
      onValueChange={(next) => onChange(next === null ? null : Math.trunc(next))}
      decrement={
        <IconButton
          variant="ghost"
          size="xs"
          showTooltip={false}
          aria-label={`${t("work_item_template.step.decrease")}: ${label}`}
          icon={<Icon icon={MinusOutline} />}
        />
      }
      increment={
        <IconButton
          variant="ghost"
          size="xs"
          showTooltip={false}
          aria-label={`${t("work_item_template.step.increase")}: ${label}`}
          icon={<Icon icon={AddOutline} />}
        />
      }
    />
  );
}

type Props = {
  workspaceSlug: string;
  step: TStepDraft;
  index: number;
  isDisabled: boolean;
  onChange: (changes: Partial<TStepDraft>) => void;
  onRemove: () => void;
  /** Puts the step with the key at the index of this list, as it is before the move. */
  onMove: (key: string, to: number) => void;
};

export const TemplateStepRow = observer(function TemplateStepRow(props: Props) {
  const { workspaceSlug, step, index, isDisabled, onChange, onRemove, onMove } = props;
  const { t } = useTranslation();
  const { getWorkspaceBySlug } = useWorkspace();
  // refs
  const rowRef = useRef<HTMLLIElement>(null);
  const handleRef = useRef<HTMLButtonElement>(null);
  // states
  const [isDragging, setIsDragging] = useState(false);
  const [edge, setEdge] = useState<"top" | "bottom" | null>(null);
  const hasDescription = !isEmptyHtmlString(step.description_html, ["img", "mention-component"]);
  const [isDescriptionOpen, setIsDescriptionOpen] = useState(false);
  // derived values
  const number = index + 1;
  const workspaceId = getWorkspaceBySlug(workspaceSlug)?.id;

  const drop = useEffectEvent((key: unknown, side: string | null) => {
    if (typeof key === "string" && key !== step.key) onMove(key, side === "bottom" ? index + 1 : index);
  });

  useEffect(() => {
    const element = rowRef.current;
    const dragHandle = handleRef.current;
    if (!element || !dragHandle || isDisabled) return;
    const showEdge = (data: Record<string | symbol, unknown>) => {
      const closest = extractClosestEdge(data);
      setEdge(closest === "top" || closest === "bottom" ? closest : null);
    };
    return combine(
      // only the handle drags, so text in the fields can be selected
      draggable({
        element,
        dragHandle,
        getInitialData: () => ({ type: DRAG_TYPE, key: step.key }),
        onDragStart: () => setIsDragging(true),
        onDrop: () => setIsDragging(false),
      }),
      dropTargetForElements({
        element,
        canDrop: ({ source }) => source.data.type === DRAG_TYPE && source.data.key !== step.key,
        getData: ({ input, element: target }) =>
          attachClosestEdge({ key: step.key }, { input, element: target, allowedEdges: ["top", "bottom"] }),
        onDrag: ({ self }) => showEdge(self.data),
        onDragLeave: () => setEdge(null),
        onDrop: ({ self, source }) => {
          setEdge(null);
          drop(source.data.key, extractClosestEdge(self.data));
        },
      })
    );
  }, [isDisabled, step.key]);

  return (
    <li ref={rowRef} data-template-step className={cn("bg-surface-1", isDragging && "opacity-40")}>
      <DropIndicator isVisible={edge === "top"} />
      <div className={cn(STEP_GRID, "py-1")}>
        {isDisabled ? (
          <span />
        ) : (
          <span
            role="presentation"
            onKeyDown={(event) => {
              if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
              event.preventDefault();
              // two further down: the place is counted before the step leaves its own
              onMove(step.key, event.key === "ArrowUp" ? index - 1 : index + 2);
            }}
          >
            <DragHandle ref={handleRef} aria-label={t("work_item_template.step.move", { index: number })} />
          </span>
        )}
        <span className="text-caption-md-regular text-tertiary">{number}</span>
        <InputGroup size="md">
          <Input
            size="md"
            aria-label={t("work_item_template.step.name_of", { index: number })}
            placeholder={t("work_item_template.step.name")}
            maxLength={255}
            value={step.name}
            disabled={isDisabled}
            onChange={(event) => onChange({ name: event.target.value })}
          />
        </InputGroup>
        <MemberSelect
          variant="select-md"
          value={step.assignee_id}
          onChange={(id) => onChange({ assignee_id: id || null })}
          clearable
          disabled={isDisabled}
          placeholder={t("work_item_template.step.assignee")}
        />
        <PrioritySelect
          variant="select-md"
          value={step.priority}
          onChange={(priority) => onChange({ priority })}
          disabled={isDisabled}
        />
        <DaysField
          label={`${t("work_item_template.step.start")}, ${number}`}
          value={step.start_offset_days}
          min={0}
          disabled={isDisabled}
          onChange={(start_offset_days) => onChange({ start_offset_days })}
        />
        <DaysField
          label={`${t("work_item_template.step.days")}, ${number}`}
          value={step.duration_days}
          min={1}
          disabled={isDisabled}
          onChange={(duration_days) => onChange({ duration_days })}
        />
        <div className="flex items-center">
          <IconButton
            variant="ghost"
            size="sm"
            aria-label={t("work_item_template.step.description", { index: number })}
            aria-expanded={isDescriptionOpen}
            icon={
              <AlignLeftOutline className={cn("size-4", hasDescription ? "text-accent-primary" : "text-placeholder")} />
            }
            onClick={() => setIsDescriptionOpen((isOpen) => !isOpen)}
          />
          {!isDisabled && (
            <IconButton
              variant="ghost"
              size="sm"
              aria-label={t("work_item_template.step.remove", { index: number })}
              icon={<Icon icon={DeleteOutline} />}
              onClick={onRemove}
            />
          )}
        </div>
      </div>
      {isDescriptionOpen && workspaceId && (
        <div className="mb-2 ml-12 rounded-md border border-subtle" data-template-step-description>
          {isDisabled ? (
            <RichTextEditor
              editable={false}
              id={step.key}
              initialValue={step.description_html}
              workspaceSlug={workspaceSlug}
              workspaceId={workspaceId}
              containerClassName="pt-3 min-h-20"
            />
          ) : (
            <RichTextEditor
              editable
              id={step.key}
              initialValue={step.description_html}
              workspaceSlug={workspaceSlug}
              workspaceId={workspaceId}
              // files belong to work items, and there is none yet
              disabledExtensions={["image"]}
              placeholder={t("work_item_template.step.description_placeholder")}
              onChange={(_json, description_html) => onChange({ description_html })}
              searchMentionCallback={(payload) => workspaceService.searchEntity(workspaceSlug, payload)}
              uploadFile={() => Promise.reject(new Error("Files are not available in templates."))}
              duplicateFile={() => Promise.reject(new Error("Files are not available in templates."))}
              containerClassName="pt-3 min-h-20"
            />
          )}
        </div>
      )}
      <DropIndicator isVisible={edge === "bottom"} />
    </li>
  );
});
