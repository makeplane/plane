/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type {
  TPortfolio,
  TPortfolioPayload,
  TPortfolioProject,
  TPortfolioProjectDetail,
  TProjectHealth,
  TProjectHealthUpdate,
  TProjectPlanningPayload,
} from "@/components/portfolios/types";
import { APIService } from "@/services/api.service";

const fail = (error: any): never => {
  throw error?.response?.data;
};

export class PortfolioService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private base(slug: string) {
    return `/api/workspaces/${slug}`;
  }

  async list(slug: string): Promise<TPortfolio[]> {
    return this.get(`${this.base(slug)}/portfolios/`)
      .then((r) => r?.data)
      .catch(fail);
  }

  async create(slug: string, data: TPortfolioPayload): Promise<TPortfolio> {
    return this.post(`${this.base(slug)}/portfolios/`, data)
      .then((r) => r?.data)
      .catch(fail);
  }

  async retrieve(slug: string, id: string): Promise<TPortfolio> {
    return this.get(`${this.base(slug)}/portfolios/${id}/`)
      .then((r) => r?.data)
      .catch(fail);
  }

  async update(slug: string, id: string, data: TPortfolioPayload): Promise<TPortfolio> {
    return this.patch(`${this.base(slug)}/portfolios/${id}/`, data)
      .then((r) => r?.data)
      .catch(fail);
  }

  async remove(slug: string, id: string): Promise<void> {
    return this.delete(`${this.base(slug)}/portfolios/${id}/`)
      .then((r) => r?.data)
      .catch(fail);
  }

  async addProjects(slug: string, id: string, projectIds: string[]): Promise<TPortfolio> {
    return this.post(`${this.base(slug)}/portfolios/${id}/projects/`, { project_ids: projectIds })
      .then((r) => r?.data)
      .catch(fail);
  }

  async removeProject(slug: string, id: string, projectId: string): Promise<void> {
    return this.delete(`${this.base(slug)}/portfolios/${id}/projects/${projectId}/`)
      .then((r) => r?.data)
      .catch(fail);
  }

  async retrieveProject(slug: string, projectId: string): Promise<TPortfolioProjectDetail> {
    return this.get(`${this.base(slug)}/portfolio-projects/${projectId}/`)
      .then((r) => r?.data)
      .catch(fail);
  }

  async updatePlanning(slug: string, projectId: string, data: TProjectPlanningPayload): Promise<TPortfolioProject> {
    return this.patch(`${this.base(slug)}/projects/${projectId}/planning/`, data)
      .then((r) => r?.data)
      .catch(fail);
  }

  async listHealthUpdates(slug: string, projectId: string): Promise<TProjectHealthUpdate[]> {
    return this.get(`${this.base(slug)}/projects/${projectId}/health-updates/`)
      .then((r) => r?.data)
      .catch(fail);
  }

  async createHealthUpdate(
    slug: string,
    projectId: string,
    data: { health: TProjectHealth; description: string }
  ): Promise<TProjectHealthUpdate> {
    return this.post(`${this.base(slug)}/projects/${projectId}/health-updates/`, data)
      .then((r) => r?.data)
      .catch(fail);
  }

  async updateHealthUpdate(
    slug: string,
    projectId: string,
    updateId: string,
    data: Partial<{ health: TProjectHealth; description: string }>
  ): Promise<TProjectHealthUpdate> {
    return this.patch(`${this.base(slug)}/projects/${projectId}/health-updates/${updateId}/`, data)
      .then((r) => r?.data)
      .catch(fail);
  }

  async deleteHealthUpdate(slug: string, projectId: string, updateId: string): Promise<void> {
    return this.delete(`${this.base(slug)}/projects/${projectId}/health-updates/${updateId}/`)
      .then((r) => r?.data)
      .catch(fail);
  }
}

export const portfolioService = new PortfolioService();
