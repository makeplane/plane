/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type { TAIModel, TAIModelPayload, TAIModelTest, TAIProvider, TAIProviderPayload } from "@plane/types";
// api service
import { APIService } from "../api.service";

const PROVIDERS_URL = "/api/instances/ai-providers/";
const MODELS_URL = "/api/instances/ai-models/";

/**
 * The instance admin's AI services and their models.
 * @extends {APIService}
 */
export class AIProviderService extends APIService {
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

  async list(): Promise<TAIProvider[]> {
    return this.unwrap<{ providers: TAIProvider[] }>(this.get(PROVIDERS_URL)).then((data) => data.providers);
  }

  async create(data: TAIProviderPayload): Promise<TAIProvider> {
    return this.unwrap(this.post(PROVIDERS_URL, data));
  }

  async update(providerId: string, data: TAIProviderPayload): Promise<TAIProvider> {
    return this.unwrap(this.patch(`${PROVIDERS_URL}${providerId}/`, data));
  }

  async remove(providerId: string): Promise<void> {
    return this.unwrap(this.delete(`${PROVIDERS_URL}${providerId}/`));
  }

  async addModel(providerId: string, data: TAIModelPayload): Promise<TAIModel> {
    return this.unwrap(this.post(`${PROVIDERS_URL}${providerId}/models/`, data));
  }

  async updateModel(modelId: string, data: TAIModelPayload): Promise<TAIModel> {
    return this.unwrap(this.patch(`${MODELS_URL}${modelId}/`, data));
  }

  async removeModel(modelId: string): Promise<void> {
    return this.unwrap(this.delete(`${MODELS_URL}${modelId}/`));
  }

  async testModel(modelId: string): Promise<TAIModelTest> {
    return this.unwrap(this.post(`${MODELS_URL}${modelId}/test/`, {}, { timeout: 60_000 }));
  }
}
