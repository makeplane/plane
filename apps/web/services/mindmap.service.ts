/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// types
import { API_BASE_URL } from "@plane/constants";
import type { TMindmap, TMindmapLink, TMindmapListItem, TMindmapNode } from "@plane/types";
// services
import { APIService } from "@/services/api.service";

export class MindmapService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private basePath(workspaceSlug: string, projectId: string): string {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}/mindmaps/`;
  }

  async list(workspaceSlug: string, projectId: string): Promise<TMindmapListItem[]> {
    return this.get(this.basePath(workspaceSlug, projectId))
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async create(workspaceSlug: string, projectId: string, name: string): Promise<TMindmap> {
    return this.post(this.basePath(workspaceSlug, projectId), { name })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async retrieve(workspaceSlug: string, projectId: string, mindmapId: string): Promise<TMindmap> {
    return this.get(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async rename(workspaceSlug: string, projectId: string, mindmapId: string, name: string): Promise<TMindmap> {
    return this.patch(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/`, { name })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async remove(workspaceSlug: string, projectId: string, mindmapId: string): Promise<void> {
    return this.delete(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createNode(
    workspaceSlug: string,
    projectId: string,
    mindmapId: string,
    data: { parent_id: string | null; text: string; module_id: string | null }
  ): Promise<TMindmapNode> {
    return this.post(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/nodes/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateNode(
    workspaceSlug: string,
    projectId: string,
    mindmapId: string,
    nodeId: string,
    data: Partial<Pick<TMindmapNode, "text" | "parent_id" | "position" | "module_id">>
  ): Promise<TMindmapNode> {
    return this.patch(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/nodes/${nodeId}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async deleteNode(workspaceSlug: string, projectId: string, mindmapId: string, nodeId: string): Promise<void> {
    return this.delete(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/nodes/${nodeId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createLink(
    workspaceSlug: string,
    projectId: string,
    mindmapId: string,
    data: { source_id: string; target_id: string; label: string }
  ): Promise<TMindmapLink> {
    return this.post(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/links/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateLink(
    workspaceSlug: string,
    projectId: string,
    mindmapId: string,
    linkId: string,
    label: string
  ): Promise<TMindmapLink> {
    return this.patch(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/links/${linkId}/`, { label })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async deleteLink(workspaceSlug: string, projectId: string, mindmapId: string, linkId: string): Promise<void> {
    return this.delete(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/links/${linkId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async fillFromModules(
    workspaceSlug: string,
    projectId: string,
    mindmapId: string
  ): Promise<{ added: number; mindmap: TMindmap }> {
    return this.post(`${this.basePath(workspaceSlug, projectId)}${mindmapId}/fill-from-modules/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
