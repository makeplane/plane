/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type { TEstimateCurrency } from "@plane/types";
// services
import { APIService } from "@/services/api.service";

export type TMemberHourlyRate = {
  id: string;
  member_id: string;
  /** In whole units of the currency (rials, not millions of rials). */
  amount: string;
  currency: TEstimateCurrency;
  /** YYYY-MM-DD */
  effective_from: string;
};

export type TMemberHourlyRates = {
  can_edit: boolean;
  /** A member may hold a rate in each currency at the same time. */
  multi_currency: boolean;
  /** Members whose rates the current user may read. */
  member_ids: string[];
  /** Newest first for each member. */
  rates: TMemberHourlyRate[];
};

export type TMemberHourlyRatePayload = Pick<TMemberHourlyRate, "amount" | "currency" | "effective_from">;

export class MemberRateService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async fetchRates(workspaceSlug: string): Promise<TMemberHourlyRates> {
    const { data } = await this.get(`/api/workspaces/${workspaceSlug}/member-rates/`);
    return data;
  }

  async setRate(workspaceSlug: string, memberId: string, payload: TMemberHourlyRatePayload): Promise<void> {
    await this.post(`/api/workspaces/${workspaceSlug}/member-rates/${memberId}/`, payload);
  }

  async removeRate(workspaceSlug: string, memberId: string, rateId: string): Promise<void> {
    await this.delete(`/api/workspaces/${workspaceSlug}/member-rates/${memberId}/${rateId}/`);
  }

  async clearRates(workspaceSlug: string, memberId: string): Promise<void> {
    await this.delete(`/api/workspaces/${workspaceSlug}/member-rates/${memberId}/`);
  }
}

const memberRateService = new MemberRateService();

export default memberRateService;
