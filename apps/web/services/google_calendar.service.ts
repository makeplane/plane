/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export class GoogleCalendarService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async getStatus(): Promise<{ connected: boolean }> {
    return this.get("/api/users/me/google-calendar/status/")
      .then((res) => res?.data)
      .catch((err) => {
        throw err?.response?.data;
      });
  }

  async getAuthUrl(): Promise<{ auth_url: string }> {
    return this.get("/api/users/me/google-calendar/connect/")
      .then((res) => res?.data)
      .catch((err) => {
        throw err?.response?.data;
      });
  }

  async disconnect(): Promise<void> {
    return this.delete("/api/users/me/google-calendar/disconnect/")
      .then(() => undefined)
      .catch((err) => {
        throw err?.response?.data;
      });
  }
}

const googleCalendarService = new GoogleCalendarService();
export default googleCalendarService;
