/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// plane imports
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TMindmap, TMindmapLink, TMindmapNode } from "@plane/types";
// services
import { MindmapService } from "@/services/mindmap.service";

const mindmapService = new MindmapService();

export type TUseMindmap = {
  mindmap: TMindmap | undefined;
  isLoading: boolean;
  error: unknown;
  addNode: (parentId: string | null, text?: string) => Promise<TMindmapNode>;
  editNode: (nodeId: string, data: Parameters<MindmapService["updateNode"]>[4]) => Promise<void>;
  removeNode: (nodeId: string) => Promise<void>;
  addLink: (sourceId: string, targetId: string, label?: string) => Promise<TMindmapLink>;
  editLink: (linkId: string, label: string) => Promise<void>;
  removeLink: (linkId: string) => Promise<void>;
  fillFromModules: () => Promise<number>;
};

/**
 * Loads one mindmap and exposes its write actions. Writes are not optimistic: each action calls
 * the API, then revalidates the map. On failure the action toasts the error and rethrows it.
 */
export const useMindmap = (workspaceSlug: string, projectId: string, mindmapId: string): TUseMindmap => {
  const { t } = useTranslation();
  const swrKey = workspaceSlug && projectId && mindmapId ? ["mindmap", workspaceSlug, projectId, mindmapId] : null;

  const { data, error, isLoading, mutate } = useSWR<TMindmap>(swrKey, () =>
    mindmapService.retrieve(workspaceSlug, projectId, mindmapId)
  );

  /**
   * Shows the API's `error` text (the service rethrows `{ error: string }`) as an error toast,
   * then rethrows so callers can react to the failure.
   */
  const handleMindmapError = (err: unknown): never => {
    const apiMessage = (err as { error?: unknown } | undefined)?.error;
    setToast({
      type: "error",
      title: t("common.toast.error"),
      message:
        typeof apiMessage === "string" && apiMessage.length > 0
          ? apiMessage
          : t("common.something_went_wrong_please_try_again"),
    });
    throw err;
  };

  const addNode = async (parentId: string | null, text?: string): Promise<TMindmapNode> => {
    try {
      const node = await mindmapService.createNode(workspaceSlug, projectId, mindmapId, {
        parent_id: parentId,
        text: text ?? "",
        module_id: null,
      });
      await mutate();
      return node;
    } catch (err) {
      return handleMindmapError(err);
    }
  };

  const editNode = async (nodeId: string, nodeData: Parameters<MindmapService["updateNode"]>[4]): Promise<void> => {
    try {
      await mindmapService.updateNode(workspaceSlug, projectId, mindmapId, nodeId, nodeData);
      await mutate();
    } catch (err) {
      handleMindmapError(err);
    }
  };

  const removeNode = async (nodeId: string): Promise<void> => {
    try {
      await mindmapService.deleteNode(workspaceSlug, projectId, mindmapId, nodeId);
      await mutate();
    } catch (err) {
      handleMindmapError(err);
    }
  };

  const addLink = async (sourceId: string, targetId: string, label?: string): Promise<TMindmapLink> => {
    try {
      const link = await mindmapService.createLink(workspaceSlug, projectId, mindmapId, {
        source_id: sourceId,
        target_id: targetId,
        label: label ?? "",
      });
      await mutate();
      return link;
    } catch (err) {
      return handleMindmapError(err);
    }
  };

  const editLink = async (linkId: string, label: string): Promise<void> => {
    try {
      await mindmapService.updateLink(workspaceSlug, projectId, mindmapId, linkId, label);
      await mutate();
    } catch (err) {
      handleMindmapError(err);
    }
  };

  const removeLink = async (linkId: string): Promise<void> => {
    try {
      await mindmapService.deleteLink(workspaceSlug, projectId, mindmapId, linkId);
      await mutate();
    } catch (err) {
      handleMindmapError(err);
    }
  };

  const fillFromModules = async (): Promise<number> => {
    try {
      const result = await mindmapService.fillFromModules(workspaceSlug, projectId, mindmapId);
      await mutate();
      return result.added;
    } catch (err) {
      return handleMindmapError(err);
    }
  };

  return {
    mindmap: data,
    isLoading,
    error,
    addNode,
    editNode,
    removeNode,
    addLink,
    editLink,
    removeLink,
    fillFromModules,
  };
};
