/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// propel
import { Icon } from "@makeplane/propel/components/icon";
import { SettingsOutline } from "@makeplane/propel/icons";
// plane
import type { TIssuePriorities } from "@plane/types";
import { ColorPicker, ColorSwatchPicker, DragHandle, DropIndicator, FavoriteStar } from "@plane/blocks/common";
import { EmojiPicker } from "@plane/blocks/emoji-icon-picker";
import { EmojiReactionGroup, EmojiReactionPicker } from "@plane/blocks/emoji-reaction";
import { OAuthOptions, PasswordInput, PasswordStrengthIndicator } from "@plane/blocks/auth";
import { Select } from "@plane/blocks/select";
import {
  CycleSelect,
  DateRangeSelect,
  DateSelect,
  EstimateSelect,
  LabelPill,
  LabelSelect,
  MemberSelect,
  ModuleSelect,
  PrioritySelect,
  ProjectSelect,
  StateSelect,
} from "@plane/blocks/property-select";
import { WorkItemPropertyCountChip } from "@plane/blocks/work-item-properties";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";
import {
  MOCK_CYCLES,
  MOCK_ESTIMATES,
  MOCK_LABELS,
  MOCK_MEMBERS,
  MOCK_MODULES,
  MOCK_PRIORITIES,
  MOCK_PROJECTS,
  MOCK_STATES,
  mockPage,
} from "./mock-data";

const SWATCHES = ["#2563EB", "#16A34A", "#F59E0B", "#DC2626", "#7C3AED"];

const PRIORITY_CHOICES = MOCK_PRIORITIES.map((priority) => ({ value: priority, name: priority }));

export function BlocksSelectorsGroup() {
  const [priority, setPriority] = useState<TIssuePriorities | null>("high");
  const [choice, setChoice] = useState<{ value: string; name: string }>(PRIORITY_CHOICES[2]);
  const [stateId, setStateId] = useState<string | null>("s-progress");
  const [cycleId, setCycleId] = useState<string | null>("c-1");
  const [memberIds, setMemberIds] = useState<string[]>(["m-ada"]);
  const [moduleId, setModuleId] = useState<string | null>("mod-1");
  const [projectId, setProjectId] = useState<string | null>("p-ds");
  const [estimate, setEstimate] = useState<string | null>("3");
  const [labelIds, setLabelIds] = useState<string[]>(["l-ui"]);
  const [date, setDate] = useState<Date | null>(new Date(2026, 11, 14));
  const [range, setRange] = useState<{ from: Date | null; to: Date | null }>({
    from: new Date(2026, 11, 1),
    to: new Date(2026, 11, 10),
  });
  const [color, setColor] = useState("#2563EB");
  const [favorite, setFavorite] = useState(false);
  const [reactions, setReactions] = useState([
    { emoji: "👍", count: 3, reacted: true, users: ["Ada", "Grace", "Linus"] },
    { emoji: "🎉", count: 1, reacted: false },
  ]);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [emojiOpen, setEmojiOpen] = useState(false);
  const [password, setPassword] = useState("");

  return (
    <DSGroup
      id="selectors"
      title="Property selects & pickers"
      description="Projia's work item property controls: priority, state, cycle, member, module, project, label, estimate and date selects, plus colour, emoji, reaction and auth widgets. They run on fixtures so they work without a workspace."
    >
      <DSComponent
        name="PrioritySelect"
        importPath="@plane/blocks/property-select"
        description="Priority picker. Shows the priority glyph and label; variant sets the trigger chrome."
      >
        <DSVariant label="variant">
          <PrioritySelect value={priority} onChange={setPriority} variant="select-md" placeholder="Priority" />
          <PrioritySelect value={priority} onChange={setPriority} variant="pill-md" placeholder="Priority" />
          <PrioritySelect value={priority} onChange={setPriority} variant="icon-md" placeholder="Priority" />
        </DSVariant>
        <DSVariant label="disabled">
          <PrioritySelect value="urgent" onChange={() => {}} variant="select-md" disabled />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="StateSelect"
        importPath="@plane/blocks/property-select"
        description="Workflow state picker. getValues is a paginated fetcher; onChange receives the chosen state id."
      >
        <DSVariant label="variant">
          <StateSelect
            getValues={(params) => mockPage(MOCK_STATES, params.search)}
            value={MOCK_STATES.find((state) => state.id === stateId) ?? null}
            onChange={setStateId}
            variant="select-md"
            placeholder="State"
            showIdentifier
          />
          <StateSelect
            getValues={(params) => mockPage(MOCK_STATES, params.search)}
            value={MOCK_STATES.find((state) => state.id === stateId) ?? null}
            onChange={setStateId}
            variant="pill-md"
            placeholder="State"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="CycleSelect"
        importPath="@plane/blocks/property-select"
        description="Cycle picker with date-derived status icons and an optional clear row."
      >
        <DSVariant label="clearable">
          <CycleSelect
            getValues={(params) => mockPage(MOCK_CYCLES, params.search)}
            value={MOCK_CYCLES.find((cycle) => cycle.id === cycleId) ?? null}
            onChange={setCycleId}
            variant="select-md"
            placeholder="Cycle"
            clearable
            clearLabel="No cycle"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MemberSelect"
        importPath="@plane/blocks/property-select"
        description="Member picker with avatars. avatar-group variants show stacked avatars for multi-assign."
      >
        <DSVariant label="variant">
          <MemberSelect
            getValues={(params) => mockPage(MOCK_MEMBERS, params.search)}
            multiple
            value={MOCK_MEMBERS.filter((member) => memberIds.includes(member.id))}
            onChange={(value: unknown) => {
              const items = Array.isArray(value) ? value : value ? [value] : [];
              setMemberIds(items.map((member: { id: string }) => member.id));
            }}
            variant="select-md"
            placeholder="Assignees"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ModuleSelect"
        importPath="@plane/blocks/property-select"
        description="Module picker: single selection from the project's modules."
      >
        <DSVariant label="variant">
          <ModuleSelect
            getValues={(params) => mockPage(MOCK_MODULES, params.search)}
            value={MOCK_MODULES.find((module) => module.id === moduleId) ?? null}
            onChange={setModuleId}
            variant="select-md"
            placeholder="Module"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ProjectSelect"
        importPath="@plane/blocks/property-select"
        description="Project picker with project identifiers and logos."
      >
        <DSVariant label="variant">
          <ProjectSelect
            getValues={(params) => mockPage(MOCK_PROJECTS, params.search)}
            value={MOCK_PROJECTS.find((project) => project.id === projectId) ?? null}
            onChange={setProjectId}
            variant="select-md"
            placeholder="Project"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="EstimateSelect"
        importPath="@plane/blocks/property-select"
        description="Estimate-point picker. The clear option maps back to no estimate."
      >
        <DSVariant label="variant">
          <EstimateSelect
            getValues={(params) =>
              mockPage(
                MOCK_ESTIMATES.map((item) => ({ ...item, name: item.displayValue })),
                params.search
              )
            }
            value={MOCK_ESTIMATES.find((item) => item.id === estimate) ?? null}
            onChange={setEstimate}
            variant="select-md"
            placeholder="Estimate"
            clearable
            clearLabel="No estimate"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="LabelSelect / LabelPill"
        importPath="@plane/blocks/property-select"
        description="Multi-select for labels. LabelPill is the coloured chip shown for each applied label."
      >
        <DSVariant label="pills">
          {MOCK_LABELS.map((label) => (
            <LabelPill key={label.id} label={label} />
          ))}
        </DSVariant>
        <DSVariant label="select">
          <LabelSelect
            getValues={(params) => mockPage(MOCK_LABELS, params.search)}
            value={MOCK_LABELS.filter((label) => labelIds.includes(label.id))}
            onChange={(value: unknown) => {
              const items = Array.isArray(value) ? value : value ? [value] : [];
              setLabelIds(items.map((label: { id: string }) => label.id));
            }}
            variant="select-md"
            placeholder="Labels"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="DateSelect"
        importPath="@plane/blocks/property-select"
        description="Single-date picker. Respects the calendar system (Gregorian or Persian) and week start; stores dates as Gregorian."
      >
        <DSVariant label="variant">
          <DateSelect
            value={date}
            onChange={setDate}
            calendarSystem="gregorian"
            weekStartsOn={0}
            formatToken="MMM dd, yyyy"
            variant="select-ghost-md"
            clearable
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="DateRangeSelect"
        importPath="@plane/blocks/property-select"
        description="Date-range picker for cycles and filters."
      >
        <DSVariant label="variant">
          <DateRangeSelect
            value={range}
            onChange={setRange}
            calendarSystem="gregorian"
            weekStartsOn={0}
            variant="select-ghost-md"
            clearable
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Select (blocks)"
        importPath="@plane/blocks/select"
        description="Generic single-value select engine with a trigger and a value. Property selects are built on it; the analytics filters use it directly."
      >
        <DSVariant label="trigger">
          <Select<{ value: string; name: string }>
            getValues={() => PRIORITY_CHOICES}
            value={choice}
            onChange={(next) => setChoice(PRIORITY_CHOICES.find((item) => item.value === next) ?? PRIORITY_CHOICES[0])}
            getOptionValue={(option) => option.value}
            getOptionLabel={(option) => option.name}
            pinSelected={false}
          >
            <Select.Trigger<{ value: string; name: string }> variant="select-md">
              {(selected) => <span className="truncate">{selected[0]?.name ?? "Pick one"}</span>}
            </Select.Trigger>
          </Select>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ColorPicker / ColorSwatchPicker"
        importPath="@plane/blocks/common"
        description="Colour input with preset swatches and a custom hex field. ColorSwatchPicker is the inline swatch row; ColorPicker wraps it in a popover."
      >
        <DSVariant label="swatches">
          <ColorSwatchPicker value={color} colors={SWATCHES} onChange={setColor} />
        </DSVariant>
        <DSVariant label="popover">
          <ColorPicker value={color} onChange={setColor} />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="FavoriteStar / DragHandle / DropIndicator"
        importPath="@plane/blocks/common"
        description="Small interaction affordances: the favourite toggle, the drag grip and the drop line shown while reordering."
      >
        <DSVariant label="favorite">
          <FavoriteStar selected={favorite} onClick={() => setFavorite((value) => !value)} />
        </DSVariant>
        <DSVariant label="drag handle">
          <DragHandle />
        </DSVariant>
        <DSVariant label="drop indicator">
          <div className="relative h-6 w-40">
            <DropIndicator isVisible />
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="EmojiPicker"
        importPath="@plane/blocks/emoji-icon-picker"
        description="Emoji and icon picker used for project and page icons. Opens in a popover with search."
      >
        <DSVariant label="popover">
          <EmojiPicker
            isOpen={emojiOpen}
            handleToggle={setEmojiOpen}
            onChange={() => setEmojiOpen(false)}
            closeOnSelect
            label="Choose icon"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="EmojiReactionGroup / EmojiReactionPicker"
        importPath="@plane/blocks/emoji-reaction"
        description="Reaction chips on comments and the picker that adds a new reaction."
      >
        <DSVariant label="group">
          <EmojiReactionGroup
            reactions={reactions}
            onReactionClick={(emojiValue) =>
              setReactions((previous) =>
                previous.map((item) =>
                  item.emoji === emojiValue
                    ? { ...item, reacted: !item.reacted, count: item.reacted ? item.count - 1 : item.count + 1 }
                    : item
                )
              )
            }
            showAddButton
            onAddReaction={() => setPickerOpen(true)}
          />
        </DSVariant>
        <DSVariant label="picker">
          <EmojiReactionPicker
            isOpen={pickerOpen}
            handleToggle={setPickerOpen}
            onChange={() => setPickerOpen(false)}
            label="Add reaction"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="WorkItemPropertyCountChip"
        importPath="@plane/blocks/work-item-properties"
        description="Chip that summarises how many properties are hidden behind an overflow menu."
      >
        <DSVariant label="count">
          <WorkItemPropertyCountChip count={5} icon={<Icon icon={SettingsOutline} />} label="Hidden properties" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="OAuthOptions"
        importPath="@plane/blocks/auth"
        description="Sign-in with provider buttons (Google, GitHub, etc.) with an optional divider."
      >
        <DSVariant label="compact">
          <OAuthOptions
            options={[
              { id: "google", text: "Continue with Google", icon: <Icon icon={SettingsOutline} />, onClick: () => {} },
              { id: "github", text: "Continue with GitHub", icon: <Icon icon={SettingsOutline} />, onClick: () => {} },
            ]}
            compact
            showDivider
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="PasswordInput / PasswordStrengthIndicator"
        importPath="@plane/blocks/auth"
        description="Password field with show/hide, and the strength meter that reads its value."
      >
        <DSVariant label="states">
          <div className="flex w-full flex-col gap-3">
            <PasswordInput id="ds-password" value={password} onChange={setPassword} placeholder="Password" />
            <PasswordStrengthIndicator password={password} />
          </div>
        </DSVariant>
      </DSComponent>
    </DSGroup>
  );
}
