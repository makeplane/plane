/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useRef } from "react";
// plane imports
import { ModuleOutline, WorkItemsOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { EUserPermissions, EUserPermissionsLevel, getRandomLabelColor } from "@plane/constants";
import type { TReferenceHandler, TReferenceSection, TReferenceSuggestion } from "@plane/editor";
import { useTranslation } from "@plane/i18n";
import { labelReferenceHref, moduleReferenceHref, newLabelName, workItemReferenceHref } from "@plane/utils";
// hooks
import { useLabel } from "@/hooks/store/use-label";
import { useUserPermissions } from "@/hooks/store/user";
import { useWorkspaceFeatureFlag } from "@/hooks/use-workspace-feature-flag";
// services
import { WorkspaceService } from "@/services/workspace.service";

const workspaceService = new WorkspaceService();

type TArgs = {
  workspaceSlug: string;
  projectId?: string;
  /** chat gates the search with its own flag, stays inside a project chat's project and offers no labels */
  context?: "chat";
};

const labelDot = (color: string) => (
  <span className="size-2.5 rounded-full bg-layer-3" style={color ? { backgroundColor: color } : undefined} />
);

const withItems = (sections: TReferenceSection[]) => sections.filter((section) => section.items.length > 0);

/** What `!` (work items and modules) and `#` (labels) offer while writing a comment. */
export function useEditorReferences({ workspaceSlug, projectId, context }: TArgs): TReferenceHandler {
  const { t } = useTranslation();
  const isEnabled = useWorkspaceFeatureFlag(workspaceSlug)(context === "chat" ? "chat" : "editor_references");
  const { createLabel } = useLabel();
  const { allowPermissions } = useUserPermissions();
  const canCreateLabel =
    !!projectId && allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);

  // the editor keeps the handler it was created with, so the handler reads the latest values from here
  const latest = useRef({ t, isEnabled, createLabel, canCreateLabel, workspaceSlug, projectId, context });
  latest.current = { t, isEnabled, createLabel, canCreateLabel, workspaceSlug, projectId, context };

  return useMemo<TReferenceHandler>(() => {
    const search = (type: "item" | "label", query: string) =>
      workspaceService.searchEditorReferences(latest.current.workspaceSlug, {
        type,
        query,
        project_id: latest.current.projectId,
        ...(latest.current.context === "chat"
          ? { context: latest.current.context, project_only: latest.current.projectId ? "true" : undefined }
          : {}),
      });

    const createSuggestion = (name: string, currentProjectId: string): TReferenceSuggestion => {
      const color = getRandomLabelColor();
      return {
        key: "create-label",
        title: latest.current.t("references.create_label", { name }),
        icon: labelDot(color),
        select: async () => {
          const { workspaceSlug: slug } = latest.current;
          try {
            const label = await latest.current.createLabel(slug, currentProjectId, { name, color });
            return { href: labelReferenceHref(slug, currentProjectId, label.id), text: `#${label.name}` };
          } catch (error) {
            console.error("Failed to create the label", error);
            setToast({
              type: "error",
              title: latest.current.t("references.create_failed.title"),
              message: latest.current.t("references.create_failed.description"),
            });
            return null;
          }
        },
      };
    };

    return {
      isEnabled: () => latest.current.isEnabled,
      get loadingText() {
        return latest.current.t("references.loading");
      },
      get emptyText() {
        return latest.current.t("references.no_results");
      },
      searchItems: async (query) => {
        const { workspaceSlug: slug } = latest.current;
        const response = await search("item", query);
        return withItems([
          {
            key: "work-items",
            title: latest.current.t("references.work_items"),
            items: (response.work_items ?? []).map((item) => {
              const identifier = `${item.project__identifier}-${item.sequence_id}`;
              return {
                key: item.id,
                title: item.name,
                subTitle: identifier,
                icon: <WorkItemsOutline className="size-3.5" />,
                select: () => ({
                  href: workItemReferenceHref(slug, item.project__identifier, item.sequence_id),
                  text: `${identifier} ${item.name}`,
                }),
              };
            }),
          },
          {
            key: "modules",
            title: latest.current.t("references.modules"),
            items: (response.modules ?? []).map((module) => ({
              key: module.id,
              title: module.name,
              subTitle: module.project__identifier,
              icon: <ModuleOutline className="size-3.5" />,
              select: () => ({ href: moduleReferenceHref(slug, module.project_id, module.id), text: module.name }),
            })),
          },
        ]);
      },
      searchTags: async (query) => {
        if (latest.current.context === "chat") return [];
        const { workspaceSlug: slug, projectId: currentProjectId, canCreateLabel: canCreate } = latest.current;
        const response = await search("label", query);
        const labels = response.labels ?? [];
        const name = canCreate && currentProjectId ? newLabelName(query, labels, currentProjectId) : null;
        return withItems([
          {
            key: "labels",
            title: latest.current.t("references.labels"),
            items: labels.map((label) => ({
              key: label.id,
              title: label.name,
              subTitle: label.project__identifier,
              icon: labelDot(label.color),
              select: () => ({ href: labelReferenceHref(slug, label.project_id, label.id), text: `#${label.name}` }),
            })),
          },
          { key: "create", items: name && currentProjectId ? [createSuggestion(name, currentProjectId)] : [] },
        ]);
      },
    };
  }, []);
}
