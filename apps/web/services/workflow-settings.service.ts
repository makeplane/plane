/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
// services
import { APIService } from "@/services/api.service";

export type TWorkflowSettingKey = "state_rollup" | "auto_close" | "blocked_gate";
export type TWorkflowSettingSource = "workspace" | "instance" | "default";

export type TWorkflowSettingItem = {
  key: TWorkflowSettingKey;
  configurable: boolean;
  value: unknown;
  source: TWorkflowSettingSource;
};

export class WorkflowSettingsService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async list(workspaceSlug: string): Promise<TWorkflowSettingItem[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/workflow-settings/`)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async update(workspaceSlug: string, key: TWorkflowSettingKey, value: unknown): Promise<TWorkflowSettingItem> {
    return this.patch(`/api/workspaces/${workspaceSlug}/workflow-settings/`, { key, value })
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
