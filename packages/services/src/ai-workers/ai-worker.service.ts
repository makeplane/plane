/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type { TAIJob, TAIWorker, TAIWorkerAdded, TAIWorkerList } from "@plane/types";
// api service
import { APIService } from "../api.service";

const WORKERS_URL = "/api/instances/ai-workers/";

/**
 * The instance admin's worker servers.
 * @extends {APIService}
 */
export class AIWorkerService extends APIService {
  constructor(BASE_URL?: string) {
    super(BASE_URL || API_BASE_URL);
  }

  async list(): Promise<TAIWorkerList> {
    return this.get(WORKERS_URL)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async add(name: string): Promise<TAIWorkerAdded> {
    return this.post(WORKERS_URL, { name })
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async update(workerId: string, data: { state?: TAIWorker["state"]; slots?: number }): Promise<TAIWorker> {
    return this.patch(`${WORKERS_URL}${workerId}/`, data)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async remove(workerId: string): Promise<void> {
    return this.delete(`${WORKERS_URL}${workerId}/`)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async test(workerId: string): Promise<TAIJob> {
    return this.post(`${WORKERS_URL}${workerId}/test/`, {})
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async job(jobId: string): Promise<TAIJob> {
    return this.get(`/api/instances/ai-jobs/${jobId}/`)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
