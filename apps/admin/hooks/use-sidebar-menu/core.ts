/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import {
  AiStarFourOutline,
  ImageOutline,
  LockOutline,
  MailOutline,
  PhoneOutline,
  SettingsOutline,
  ShieldOutline,
  WorkspaceOutline,
} from "@makeplane/propel/icons";
import { CreditCard, Layers, Server, Workflow, Gauge } from "lucide-react";
// types
import type { TSidebarMenuItem } from "./types";

export type TCoreSidebarMenuKey =
  | "general"
  | "email"
  | "notification-channels"
  | "billing"
  | "plans-access"
  | "workflow"
  | "workspace"
  | "authentication"
  | "access-policy"
  | "ai"
  | "ai-workers"
  | "ai-quota"
  | "image";

export const coreSidebarMenuLinks: Record<TCoreSidebarMenuKey, TSidebarMenuItem> = {
  general: {
    Icon: SettingsOutline,
    nameKey: "menu.general",
    descriptionKey: "menu.general_hint",
    href: `/general/`,
  },
  email: {
    Icon: MailOutline,
    nameKey: "menu.email",
    descriptionKey: "menu.email_hint",
    href: `/email/`,
  },
  "notification-channels": {
    Icon: PhoneOutline,
    nameKey: "menu.notifications",
    descriptionKey: "menu.notifications_hint",
    href: `/notification-channels/`,
  },
  billing: {
    Icon: CreditCard,
    nameKey: "menu.billing",
    descriptionKey: "menu.billing_hint",
    href: `/billing/analytics/`,
  },
  "plans-access": {
    Icon: Layers,
    nameKey: "menu.plans_access",
    descriptionKey: "menu.plans_access_hint",
    href: `/plans-access/plans/`,
  },
  workflow: {
    Icon: Workflow,
    nameKey: "menu.workflow",
    descriptionKey: "menu.workflow_hint",
    href: `/workflow/`,
  },
  workspace: {
    Icon: WorkspaceOutline,
    nameKey: "menu.workspaces",
    descriptionKey: "menu.workspaces_hint",
    href: `/workspace/`,
  },
  authentication: {
    Icon: LockOutline,
    nameKey: "menu.authentication",
    descriptionKey: "menu.authentication_hint",
    href: `/authentication/`,
  },
  "access-policy": {
    Icon: ShieldOutline,
    nameKey: "menu.access",
    descriptionKey: "menu.access_hint",
    href: `/access-policy/`,
  },
  ai: {
    Icon: AiStarFourOutline,
    nameKey: "menu.ai",
    descriptionKey: "menu.ai_hint",
    href: `/ai/`,
  },
  "ai-workers": {
    Icon: Server,
    nameKey: "menu.ai_workers",
    descriptionKey: "menu.ai_workers_hint",
    href: `/ai-workers/`,
  },
  "ai-quota": {
    Icon: Gauge,
    nameKey: "menu.ai_quota",
    descriptionKey: "menu.ai_quota_hint",
    href: `/ai-quota/`,
  },
  image: {
    Icon: ImageOutline,
    nameKey: "menu.image",
    descriptionKey: "menu.image_hint",
    href: `/image/`,
  },
};
