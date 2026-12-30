/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type { TWorkItemTemplate, TWorkItemTemplatePayload } from "@plane/types";
// services
import { APIService } from "@/services/api.service";

const data = <T>(request: Promise<{ data: T }>): Promise<T> =>
  request
    .then((response) => response?.data)
    .catch((error) => {
      throw error?.response?.data;
    });

export class WorkItemTemplateService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  list(workspaceSlug: string): Promise<TWorkItemTemplate[]> {
    return data(this.get(`/api/workspaces/${workspaceSlug}/work-item-templates/`));
  }

  retrieve(workspaceSlug: string, id: string): Promise<TWorkItemTemplate> {
    return data(this.get(`/api/workspaces/${workspaceSlug}/work-item-templates/${id}/`));
  }

  create(workspaceSlug: string, payload: TWorkItemTemplatePayload): Promise<TWorkItemTemplate> {
    return data(this.post(`/api/workspaces/${workspaceSlug}/work-item-templates/`, payload));
  }

  update(workspaceSlug: string, id: string, payload: TWorkItemTemplatePayload): Promise<TWorkItemTemplate> {
    return data(this.patch(`/api/workspaces/${workspaceSlug}/work-item-templates/${id}/`, payload));
  }

  remove(workspaceSlug: string, id: string): Promise<void> {
    return data(this.delete(`/api/workspaces/${workspaceSlug}/work-item-templates/${id}/`));
  }
}
