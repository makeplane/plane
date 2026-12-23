/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type { TWorkspaceWorkflowRule } from "@plane/types";
// services
import { APIService } from "@/services/api.service";

export class WorkflowRulesService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  /** The rules that are on for the instance, and whether this workspace takes part. */
  async list(workspaceSlug: string): Promise<TWorkspaceWorkflowRule[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/workflow-rules/`)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async set(workspaceSlug: string, ruleId: string, isOn: boolean): Promise<TWorkspaceWorkflowRule> {
    return this.patch(`/api/workspaces/${workspaceSlug}/workflow-rules/${ruleId}/`, { is_on: isOn })
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
