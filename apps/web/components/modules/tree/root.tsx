/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { MODULE_LEVELS, MODULE_STATUS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { EstimateOutline, TickOutline } from "@makeplane/propel/icons";
import { ProgressRing } from "@plane/blocks/progress";
import { EEstimateSystem } from "@plane/types";
import type { IModule } from "@plane/types";
import { buildModuleTree, renderFormattedDate } from "@plane/utils";
import type { TModuleTreeNode } from "@plane/utils";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useMember } from "@/hooks/store/use-member";
import { useModule } from "@/hooks/store/use-module";
// local imports
import { TreeRow } from "./row";
import { ModuleTreeWorkItems } from "./work-items";

type Props = {
  workspaceSlug: string;
  projectId: string;
  /** The modules matching the current search and filters. */
  moduleIds: string[];
};

/** Modules as a tree, each branch opening into its sub-modules and then its work items. */
export const ModuleTreeView = observer(function ModuleTreeView(props: Props) {
  const { workspaceSlug, projectId, moduleIds } = props;
  const { t } = useTranslation();
  const { getAllProjectModules, getVisibleModuleLevels, getProjectModuleIds } = useModule();
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  // derived values
  const all = getAllProjectModules(projectId);
  const shown = new Set(moduleIds);
  const ordered = [
    ...moduleIds.flatMap((id) => all.filter((m) => m.id === id)),
    ...all.filter((m) => !shown.has(m.id)),
  ];
  const { roots, hidden } = buildModuleTree(ordered, getVisibleModuleLevels(projectId), moduleIds);
  const isFiltered = moduleIds.length < (getProjectModuleIds(projectId)?.length ?? 0);

  const isOpen = (id: string, byDefault: boolean) => toggled[id] ?? byDefault;
  const toggle = (id: string, byDefault: boolean) => setToggled({ ...toggled, [id]: !isOpen(id, byDefault) });

  const renderNode = (node: TModuleTreeNode<IModule>, depth: number) => {
    const byDefault = isFiltered && node.isContext;
    const open = isOpen(node.module.id, byDefault);
    return (
      <div key={node.module.id}>
        <ModuleRow
          workspaceSlug={workspaceSlug}
          moduleId={node.module.id}
          depth={depth}
          isOpen={open}
          isContext={node.isContext}
          onToggle={() => toggle(node.module.id, byDefault)}
        />
        {open && (
          <>
            {node.children.map((child) => renderNode(child, depth + 1))}
            <ModuleTreeWorkItems
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              sourceIds={node.sourceIds}
              depth={depth + 1}
            />
          </>
        )}
      </div>
    );
  };

  return (
    <div className="vertical-scrollbar scrollbar-lg size-full overflow-y-auto">
      {roots.map((node) => renderNode(node, 0))}
      {hidden.length > 0 && (
        <>
          <TreeRow
            depth={0}
            isOpen={isOpen("hidden", false)}
            onToggle={() => toggle("hidden", false)}
            toggleLabel={t("module.hierarchy.tree.hidden_modules")}
          >
            <span className="text-secondary">{t("module.hierarchy.tree.hidden_modules")}</span>
          </TreeRow>
          {isOpen("hidden", false) && (
            <ModuleTreeWorkItems
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              sourceIds={hidden.map((m) => m.id)}
              depth={1}
            />
          )}
        </>
      )}
    </div>
  );
});

type TModuleRowProps = {
  workspaceSlug: string;
  moduleId: string;
  depth: number;
  isOpen: boolean;
  isContext: boolean;
  onToggle: () => void;
};

const ModuleRow = observer(function ModuleRow(props: TModuleRowProps) {
  const { workspaceSlug, moduleId, depth, isOpen, isContext, onToggle } = props;
  const { t } = useTranslation();
  const { getModuleWithProgress } = useModule();
  const { getUserDetails } = useMember();
  const { areEstimateEnabledByProjectId, currentActiveEstimateIdByProjectId, estimateById } = useProjectEstimates();
  const module = getModuleWithProgress(moduleId);
  if (!module) return null;

  // points are only summed for a points estimate, which is the primary one whenever the project has it
  const estimateId = module.project_id ? currentActiveEstimateIdByProjectId(module.project_id) : undefined;
  const showPoints =
    !!module.project_id &&
    areEstimateEnabledByProjectId(module.project_id) &&
    !!estimateId &&
    estimateById(estimateId)?.type === EEstimateSystem.POINTS;
  const [donePoints, totalPoints] = [module.completed_estimate_points, module.total_estimate_points].map(
    (value) => Math.round((value ?? 0) * 100) / 100
  );

  const level = MODULE_LEVELS.find((option) => option.value === module.level);
  const status = MODULE_STATUS.find((option) => option.value === module.status);
  const scope = Math.max(module.total_issues - module.cancelled_issues, 0);
  const percent = scope > 0 ? Math.floor((Math.min(module.completed_issues, scope) * 100) / scope) : 0;
  const dates = [module.start_date, module.target_date].map((date) => (date ? renderFormattedDate(date) : null));

  return (
    <TreeRow
      depth={depth}
      isOpen={isOpen}
      onToggle={onToggle}
      toggleLabel={module.name}
      className={isContext ? "opacity-60" : undefined}
    >
      <ProgressRing value={percent} size={28} strokeWidth={3} aria-label={t("common.progress")}>
        {percent === 100 ? (
          <TickOutline className="h-3 w-3 text-accent-primary" />
        ) : (
          <span className="text-caption-2xs-regular text-tertiary">{`${percent}%`}</span>
        )}
      </ProgressRing>
      {level && <span className="shrink-0 rounded-sm bg-surface-2 px-1.5 text-tertiary">{t(level.i18n_label)}</span>}
      <Link
        href={`/${workspaceSlug}/projects/${module.project_id}/modules/${module.id}`}
        className="min-w-0 truncate text-body-xs-medium text-primary hover:underline"
      >
        {module.name}
      </Link>
      <div className="ml-auto flex shrink-0 items-center gap-3 text-tertiary">
        {status && <span className="hidden md:inline">{t(status.i18n_label)}</span>}
        {module.lead_id && <span className="hidden lg:inline">{getUserDetails(module.lead_id)?.display_name}</span>}
        {dates.some(Boolean) && <span className="hidden lg:inline">{dates.map((d) => d ?? "…").join(" – ")}</span>}
        {showPoints && (
          <span
            className="flex w-16 items-center justify-end gap-1 tabular-nums"
            title={t("project_settings.estimates.systems.points.label")}
          >
            <EstimateOutline aria-label={t("project_settings.estimates.systems.points.label")} className="size-3.5" />
            {donePoints}/{totalPoints}
          </span>
        )}
        <span className="w-20 text-right tabular-nums">
          {module.completed_issues}/{module.total_issues} · {percent}%
        </span>
      </div>
    </TreeRow>
  );
});
