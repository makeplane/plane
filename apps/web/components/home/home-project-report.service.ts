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
