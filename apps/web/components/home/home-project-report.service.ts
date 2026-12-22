/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TModuleLevel = "epic" | "story" | "feature";

/** Figures of a set of work items for the selected attribute. Values are null when the attribute has none here. */
export type TProgressFigures = {
  work_items: number;
  done_work_items: number;
  value: number | null;
  done_value: number | null;
  progress: number;
};

export type TModuleReportRow = TProgressFigures & {
  id: string;
  name: string;
  level: TModuleLevel;
  status: string;
  parent_id: string | null;
};

/** Progress of the work items of one priority, by count. */
export type TWorkItemPriorityRow = {
  priority: string;
  work_items: number;
  done_work_items: number;
  progress: number;
};

/** The work items count, offered beside the estimates. Each work item is one unit of it. */
export const WORK_ITEMS_ATTRIBUTE_TYPE = "work_items";

export type TProjectAttribute = {
  id: string;
  name: string;
  type: string;
  is_primary: boolean;
  /** Cost attributes only. */
  currency?: string;
};

export type TModuleReport = {
  selected_attribute_id: string | null;
  attributes: TProjectAttribute[];
  value_available: boolean;
  project: TProgressFigures;
  module_status: Record<string, number>;
  modules: TModuleReportRow[];
  /** Work items by state group, and progress by priority. A server that predates them sends neither. */
  work_item_status?: Record<string, number>;
  work_item_priority?: TWorkItemPriorityRow[];
};

/** Reads the Home project report. */
export class HomeProjectReportService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  /** Module progress of a project for one attribute. Without an estimate id the primary attribute is used. */
  async moduleReport(workspaceSlug: string, projectId: string, estimateId?: string): Promise<TModuleReport> {
    const query = estimateId ? `?estimate_id=${encodeURIComponent(estimateId)}` : "";
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/module-report/${query}`).then(
      (response) => response?.data as TModuleReport
    );
  }
}
