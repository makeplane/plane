/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TAccuracyAttribute = {
  id: string;
  name: string;
  type: "points" | "categories" | "time" | "cost";
  is_primary: boolean;
  time_unit: string;
  currency: string;
};

export type TAccuracyValueRow = {
  label: string;
  items: number;
  accurate: number;
  over: number;
  under: number;
  /** null for categories, which cannot be added up. */
  average_spend: number | null;
};

export type TAccuracyMiss = {
  id: string;
  name: string;
  sequence_id: number;
  estimate: string;
  spend: string;
  deviation_percent: number | null;
  /** How far apart on the scale, for categories only. */
  steps: number | null;
};

export type TAccuracyReport = {
  completed: number;
  without_estimate: number;
  without_spend: number;
  measured: number;
  accurate: number;
  over: number;
  under: number;
  accurate_percent: number | null;
  total_deviation_percent: number | null;
  by_estimate: TAccuracyValueRow[];
  largest_misses: TAccuracyMiss[];
};

export type TEstimateAccuracy = {
  attributes: TAccuracyAttribute[];
  selected_attribute_id: string | null;
  /** false when the attribute is cost and the user may not see it. */
  visible: boolean;
  project_identifier: string;
  report: TAccuracyReport | null;
};

export class EstimateAccuracyService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  /** Rejects with the response body, so callers can read its `code`. */
  async retrieve(workspaceSlug: string, projectId: string, estimateId?: string): Promise<TEstimateAccuracy> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/estimate-accuracy/`, {
      params: estimateId ? { estimate_id: estimateId } : {},
    })
      .then((response) => response?.data as TEstimateAccuracy)
      .catch((error) => {
        throw error?.response?.data ?? error;
      });
  }
}
