/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type { TAIAssistantStatus, TAIConversation, TAIScreenContext, TAIAssistantMode } from "@plane/types";
// api service
import { APIService } from "../api.service";

type TSendOptions = { model?: string; mode?: TAIAssistantMode; skills?: string[] };

/**
 * The assistant: a user's own conversations in a workspace, and the changes waiting for their approval.
 * @extends {APIService}
 */
export class AIAssistantService extends APIService {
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

  async status(workspaceSlug: string): Promise<TAIAssistantStatus> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/assistant/`));
  }

  async conversation(workspaceSlug: string, id: string): Promise<TAIConversation> {
    return this.unwrap(this.get(`/api/workspaces/${workspaceSlug}/assistant/conversations/${id}/`));
  }

  async start(
    workspaceSlug: string,
    message: string,
    context: TAIScreenContext,
    options: TSendOptions = {}
  ): Promise<TAIConversation> {
    return this.unwrap(
      this.post(`/api/workspaces/${workspaceSlug}/assistant/conversations/`, { message, context, ...options })
    );
  }

  async send(
    workspaceSlug: string,
    id: string,
    message: string,
    context: TAIScreenContext,
    options: TSendOptions = {}
  ): Promise<TAIConversation> {
    return this.unwrap(
      this.post(`/api/workspaces/${workspaceSlug}/assistant/conversations/${id}/messages/`, {
        message,
        context,
        ...options,
      })
    );
  }

  async decide(workspaceSlug: string, actionId: string, decision: "approve" | "reject"): Promise<TAIConversation> {
    return this.unwrap(this.post(`/api/workspaces/${workspaceSlug}/assistant/actions/${actionId}/${decision}/`, {}));
  }

  async remove(workspaceSlug: string, id: string): Promise<void> {
    return this.unwrap(this.delete(`/api/workspaces/${workspaceSlug}/assistant/conversations/${id}/`));
  }
}
