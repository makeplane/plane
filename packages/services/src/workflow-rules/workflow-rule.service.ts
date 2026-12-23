/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type { TWorkflowRenewalRule, TWorkflowRule, TWorkflowRulePayload, TWorkflowRun } from "@plane/types";
// api service
import { APIService } from "../api.service";

const RULES_URL = "/api/instances/workflow-rules/";
const RENEWAL_URL = "/api/billing/admin/renewal-notifications/";

/**
 * The instance admin's side of the workflow engine.
 * @extends {APIService}
 */
export class WorkflowRuleService extends APIService {
  constructor(BASE_URL?: string) {
    super(BASE_URL || API_BASE_URL);
  }

  async list(): Promise<TWorkflowRule[]> {
    return this.get(RULES_URL)
      .then((response) => response.data.rules)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async create(data: TWorkflowRulePayload): Promise<TWorkflowRule> {
    return this.post(RULES_URL, data)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async update(ruleId: string, data: Partial<TWorkflowRulePayload> & { is_enabled?: boolean }): Promise<TWorkflowRule> {
    return this.patch(`${RULES_URL}${ruleId}/`, data)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async remove(ruleId: string): Promise<void> {
    return this.delete(`${RULES_URL}${ruleId}/`)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** The latest runs, of one rule or of all of them. */
  async runs(ruleId?: string): Promise<TWorkflowRun[]> {
    return this.get(`${RULES_URL}runs/`, { params: ruleId ? { rule: ruleId } : {} })
      .then((response) => response.data.runs)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async renewalRule(): Promise<TWorkflowRenewalRule> {
    return this.get(RENEWAL_URL)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateRenewalRule(data: Partial<TWorkflowRenewalRule>): Promise<TWorkflowRenewalRule> {
    return this.patch(RENEWAL_URL, data)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
