/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type { TAIChatModel, TAIModelAccess } from "@plane/types";
// api service
import { APIService } from "../api.service";

/**
 * The models a member may choose from, and what a workspace's managers switch on and off.
 * @extends {APIService}
 */
export class AIModelService extends APIService {
  constructor(BASE_URL?: string) {
    super(BASE_URL || API_BASE_URL);
  }

  private unwrap<T>(request: Promise<{ data: T }>): Promise<T> {
    return request
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async mine(workspaceSlug: string): Promise<TAIChatModel[]> {
    return this.unwrap<{ models: TAIChatModel[] }>(this.get(`/api/workspaces/${workspaceSlug}/ai-models/`)).then(
      (data) => data.models
    );
  }

  async access(workspaceSlug: string): Promise<TAIModelAccess> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/ai-model-access/`));
  }

  /** Without a member it is the switch of the whole workspace. */
  async setAllowed(workspaceSlug: string, model: string, allowed: boolean, member?: string): Promise<TAIModelAccess> {
    return this.unwrap(this.patch(`/api/workspaces/${workspaceSlug}/ai-model-access/`, { model, allowed, member }));
  }
}
