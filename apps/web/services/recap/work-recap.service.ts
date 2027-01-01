/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TWorkRecapScope = "mine" | "all";

export type TWorkRecapFilters = {
  start_date: string;
  end_date: string;
  project_ids?: string[];
  assignee_ids?: string[];
  state_groups?: string[];
  include_archived?: boolean;
  scope?: TWorkRecapScope;
};

export type TWorkRecapItem = {
  id: string;
  identifier: string;
  name: string;
  project_id: string;
  project_name: string;
  state_name: string;
  state_group: string;
  priority: string;
  assignees: string;
  labels: string;
  cycle_name: string;
  modules: string;
  start_date: string;
  target_date: string;
  completed_at: string;
  estimate: string;
  description: string;
};

export type TWorkRecapSummary = {
  total_tasks: number;
  completed_tasks: number;
  total_projects: number;
  by_project: Array<{
    project_id: string;
    project_name: string;
    count: number;
  }>;
  by_priority: Record<string, number>;
  by_state_group: Record<string, number>;
};

export type TWorkRecapPreviewResponse = {
  workspace_name: string;
  period: {
    start_date: string | null;
    end_date: string | null;
  };
  assignee_scope_label: string;
  state_groups: string[];
  is_workspace_admin: boolean;
  summary: TWorkRecapSummary;
  total_count: number;
  items: TWorkRecapItem[];
};

function extractFilename(contentDisposition: string | undefined, fallback: string): string {
  if (!contentDisposition) return fallback;
  const match = /filename\*?=(?:UTF-8''|")?([^";\n]+)"?/i.exec(contentDisposition);
  if (!match?.[1]) return fallback;
  try {
    return decodeURIComponent(match[1].trim());
  } catch {
    return match[1].trim();
  }
}

export class WorkRecapService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async getRecapPreview(workspaceSlug: string, filters: TWorkRecapFilters): Promise<TWorkRecapPreviewResponse> {
    const queryParams: Record<string, string> = {
      start_date: filters.start_date,
      end_date: filters.end_date,
      include_archived: String(filters.include_archived ?? true),
      scope: filters.scope ?? "mine",
    };

    if (filters.project_ids && filters.project_ids.length > 0) {
      queryParams.project_ids = filters.project_ids.join(",");
    }
    if (filters.assignee_ids && filters.assignee_ids.length > 0) {
      queryParams.assignee_ids = filters.assignee_ids.join(",");
    }
    if (filters.state_groups && filters.state_groups.length > 0) {
      queryParams.state_groups = filters.state_groups.join(",");
    }

    return this.get(`/api/workspaces/${workspaceSlug}/work-recap/preview/`, { params: queryParams })
      .then((response) => response.data as TWorkRecapPreviewResponse)
      .catch((error) => {
        throw error?.response?.data ?? error;
      });
  }

  async downloadRecapExcel(workspaceSlug: string, filters: TWorkRecapFilters): Promise<string> {
    const response = await this.post(
      `/api/workspaces/${workspaceSlug}/work-recap/export/`,
      {
        start_date: filters.start_date,
        end_date: filters.end_date,
        project_ids: filters.project_ids ?? [],
        assignee_ids: filters.assignee_ids ?? [],
        state_groups: filters.state_groups ?? ["completed"],
        include_archived: filters.include_archived ?? true,
        scope: filters.scope ?? "mine",
      },
      {
        responseType: "blob",
      }
    );

    const fallbackName = `work-recap-${workspaceSlug}-${filters.start_date}_to_${filters.end_date}.xlsx`;
    const filename = extractFilename(response.headers?.["content-disposition"], fallbackName);

    const blob = new Blob([response.data], {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", filename);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);

    return filename;
  }
}

export const workRecapService = new WorkRecapService();
