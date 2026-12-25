/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type {
  TAICap,
  TAIPack,
  TAIPackCatalog,
  TAIPurchase,
  TAIQuotaOverview,
  TAIQuotaSettings,
  TAIWorkspaceUsage,
} from "@plane/types";
// api service
import { APIService } from "../api.service";

/**
 * Token quota: a workspace's usage and member caps, and the instance admin's capacity and shares.
 * @extends {APIService}
 */
export class AIQuotaService extends APIService {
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

  async usage(workspaceSlug: string): Promise<TAIWorkspaceUsage> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/ai-usage/`));
  }

  async setMemberCap(workspaceSlug: string, member: string | null, cap: TAICap): Promise<void> {
    return this.unwrap(this.put(`/api/workspaces/${workspaceSlug}/ai-quotas/`, { member, ...cap }));
  }

  async buyPack(workspaceSlug: string, packId: string, requestId: string, beforePlan: boolean): Promise<TAIPurchase> {
    return this.unwrap(
      this.post(`/api/workspaces/${workspaceSlug}/ai-packs/${packId}/buy/`, {
        request_id: requestId,
        before_plan: beforePlan,
      })
    );
  }

  async setPurchaseOrder(workspaceSlug: string, purchaseId: string, beforePlan: boolean): Promise<TAIPurchase> {
    return this.unwrap(
      this.patch(`/api/workspaces/${workspaceSlug}/ai-purchases/${purchaseId}/`, { before_plan: beforePlan })
    );
  }

  async packs(): Promise<TAIPackCatalog> {
    return this.unwrap(this.get("/api/instances/ai-packs/"));
  }

  async createPack(data: Partial<TAIPack>): Promise<TAIPack> {
    return this.unwrap(this.post("/api/instances/ai-packs/", data));
  }

  async updatePack(packId: string, data: Partial<TAIPack>): Promise<TAIPack> {
    return this.unwrap(this.patch(`/api/instances/ai-packs/${packId}/`, data));
  }

  async removePack(packId: string): Promise<void> {
    return this.unwrap(this.delete(`/api/instances/ai-packs/${packId}/`));
  }

  async overview(search?: string): Promise<TAIQuotaOverview> {
    return this.unwrap(this.get("/api/instances/ai-quota/", { params: search ? { q: search } : {} }));
  }

  async updateSettings(data: Partial<TAIQuotaSettings>): Promise<TAIQuotaSettings> {
    return this.unwrap(this.patch("/api/instances/ai-quota/", data));
  }

  async setWorkspaceShare(workspaceId: string, share: TAICap): Promise<void> {
    return this.unwrap(this.put(`/api/instances/ai-quota/workspaces/${workspaceId}/`, share));
  }
}
