/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type {
  TProductTemplateTask,
  TWorkItemTemplate,
  TWorkItemTemplateApplied,
  TWorkItemTemplateApplyPayload,
  TWorkItemTemplatePayload,
  TWorkItemTemplatePlan,
} from "@plane/types";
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

  private productUrl(workspaceSlug: string, projectId: string, productId: string) {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${productId}`;
  }

  /** Counts the tasks without creating them. */
  preview(
    workspaceSlug: string,
    projectId: string,
    productId: string,
    payload: TWorkItemTemplateApplyPayload
  ): Promise<TWorkItemTemplatePlan> {
    const url = `${this.productUrl(workspaceSlug, projectId, productId)}/apply-template/`;
    return data(this.post(url, { ...payload, preview: true }));
  }

  apply(
    workspaceSlug: string,
    projectId: string,
    productId: string,
    payload: TWorkItemTemplateApplyPayload
  ): Promise<TWorkItemTemplateApplied> {
    return data(this.post(`${this.productUrl(workspaceSlug, projectId, productId)}/apply-template/`, payload));
  }

  /** Tasks that templates created for the product, in the projects the user is in. */
  productTasks(workspaceSlug: string, projectId: string, productId: string): Promise<TProductTemplateTask[]> {
    return data(this.get(`${this.productUrl(workspaceSlug, projectId, productId)}/template-tasks/`));
  }
}
