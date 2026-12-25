import type { TAdminMessageKey } from "@/i18n/admin-messages"; /**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** Breadcrumb labels that read the same in every language. */
export const CORE_HEADER_SEGMENT_LABELS: Record<string, string> = {
  google: "Google",
  github: "GitHub",
  gitlab: "GitLab",
  gitea: "Gitea",
};

/** Breadcrumb labels translated through the admin dictionary, keyed by URL segment. */
export const CORE_HEADER_SEGMENT_KEYS: Record<string, TAdminMessageKey> = {
  general: "header.general",
  ai: "header.ai",
  "ai-workers": "header.ai_workers",
  "ai-quota": "header.ai_quota",
  help: "header.help",
  email: "header.email",
  authentication: "header.authentication",
  image: "header.image",
  workspace: "header.workspace",
  create: "header.create",
  billing: "header.billing",
  "plans-access": "header.plans_access",
  "notification-channels": "header.notifications",
  "access-policy": "header.access",
  analytics: "header.analytics",
  transactions: "header.transactions",
  "payment-queue": "header.payment_queue",
  "access-log": "header.access_log",
  "sms-report": "header.sms_report",
  plans: "header.plans",
  workspaces: "header.workspaces",
  "feature-flags": "header.feature_flags",
  gateways: "header.gateways",
  routing: "header.routing",
  workflow: "header.workflow",
};
