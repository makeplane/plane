/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
import { useController } from "react-hook-form";
import type { Control, UseFormSetValue } from "react-hook-form";
// plane imports
import { ModuleOutline } from "@makeplane/propel/icons";
import { moduleOptionTrailing } from "@plane/blocks/property-select";
import { Select } from "@plane/blocks/select";
import { MODULE_LEVELS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { IModule, TModuleLevel } from "@plane/types";
import {
  ALL_MODULE_LEVELS,
  getAllowedModuleLevels,
  getAllowedParentModules,
  getDefaultModuleLevel,
  getEffectiveParentId,
  getModulePath,
  sortModulesAsTree,
} from "@plane/utils";
// hooks
import { useModule } from "@/hooks/store/use-module";

type Props = {
  control: Control<IModule, any>;
  setValue: UseFormSetValue<IModule>;
  workspaceSlug: string | undefined;
  projectId: string;
  /** The module being edited; absent while creating. */
  data?: IModule;
  /** Preset parent of a new module. */
  defaultParentId?: string;
};

type TParentOption = { id: string; name: string; levelLabel?: string };

/** Level and parent pickers of the module form. Renders nothing while the project is flat. */
export const ModuleHierarchyFields = observer(function ModuleHierarchyFields(props: Props) {
  const { control, setValue, workspaceSlug, projectId, data, defaultParentId } = props;
  // hooks
  const { t } = useTranslation();
  const { getAllProjectModules, getModuleLevels, getVisibleModuleLevels, fetchModules, fetchedMap } = useModule();
  const {
    field: { value: level, onChange: onLevelChange },
  } = useController({ control, name: "level" });
  const {
    field: { value: parentId, onChange: onParentChange },
  } = useController({ control, name: "parent_id" });
  // derived values
  const modules = getAllProjectModules(projectId);
  const byId = Object.fromEntries(modules.map((m) => [m.id, m]));
  const levels = getModuleLevels(projectId);
  const visibleLevels = getVisibleModuleLevels(projectId);
  const preset = defaultParentId ? byId[defaultParentId] : undefined;
  const presetId = preset?.id ?? null;
  const initialLevel = getDefaultModuleLevel(levels, preset?.level);
  const levelOptions = getAllowedModuleLevels(levels, modules, data);
  const levelLabel = (value: TModuleLevel) =>
    t(MODULE_LEVELS.find((option) => option.value === value)?.i18n_label ?? "");
  const parents = level
    ? sortModulesAsTree(getAllowedParentModules(modules, level, levels, data?.id), byId, visibleLevels)
    : [];
  const noParent: TParentOption = { id: "", name: t("module.hierarchy.no_parent") };
  const parentOptions = [
    noParent,
    ...parents.map((m) => ({
      id: m.id,
      name: getModulePath(m.id, byId, visibleLevels),
      levelLabel: levelLabel(m.level),
    })),
  ];
  // a parent on a hidden level stays stored; the nearest visible ancestor stands in for it
  const stored = parentId ? byId[parentId] : undefined;
  const isStoredHidden = !!stored && !visibleLevels.includes(stored.level);
  const shownId = isStoredHidden && data ? getEffectiveParentId(data.id, byId, visibleLevels) : parentId;
  const selectedParent = shownId ? { id: shownId, name: getModulePath(shownId, byId, visibleLevels) } : noParent;

  useEffect(() => {
    if (workspaceSlug && projectId && !fetchedMap[projectId]) void fetchModules(workspaceSlug, projectId);
  }, [workspaceSlug, projectId, fetchedMap, fetchModules]);

  // a new module starts right below its preset parent, and again whenever the target project changes
  useEffect(() => {
    if (data || !projectId) return;
    setValue("level", initialLevel);
    setValue("parent_id", presetId);
  }, [data, projectId, initialLevel, presetId, setValue]);

  const handleLevelChange = (value: TModuleLevel) => {
    onLevelChange(value);
    if (stored && ALL_MODULE_LEVELS.indexOf(stored.level) >= ALL_MODULE_LEVELS.indexOf(value)) onParentChange(null);
  };

  return (
    <>
      {level && levelOptions.length > 1 && (
        <Select<TModuleLevel>
          getValues={() => levelOptions}
          value={level}
          onChange={(value) => handleLevelChange(value as TModuleLevel)}
          getOptionValue={(value) => value}
          getOptionLabel={levelLabel}
          showSearch={false}
          pinSelected={false}
        >
          <Select.Trigger variant="pill-sm" appendIcon={null} prependIcon={<ModuleOutline />}>
            {`${t("module.hierarchy.level")}: ${levelLabel(level)}`}
          </Select.Trigger>
        </Select>
      )}
      {(parents.length > 0 || !!parentId) && (
        <Select<TParentOption>
          getValues={() => parentOptions}
          value={selectedParent}
          onChange={(value) => onParentChange((value as string) || null)}
          getOptionValue={(option) => option.id}
          getOptionLabel={(option) => option.name}
          getOptionTrailing={(option) => moduleOptionTrailing(option, false)}
          pinSelected={false}
        >
          <Select.Trigger variant="pill-sm" appendIcon={null} prependIcon={<ModuleOutline />}>
            <span className="max-w-60 truncate">{`${t("module.hierarchy.parent")}: ${selectedParent.name}`}</span>
          </Select.Trigger>
        </Select>
      )}
    </>
  );
});
