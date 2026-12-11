/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export interface IWebhookEventSubscriptions {
  cycle: boolean;
  issue: boolean;
  issue_comment: boolean;
  module: boolean;
  project: boolean;
}

export interface IWebhook extends IWebhookEventSubscriptions {
  created_at: string;
  id: string;
  is_active: boolean;
  is_internal?: boolean;
  secret_key?: string;
  updated_at: string;
  url: string;
  version?: string;
  workspace?: string;
}

export type TWebhookPayload = IWebhookEventSubscriptions & {
  is_active?: boolean;
  url: string;
};

export type TWebhookEventTypes = "all" | "individual";
