/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// local imports
import { coreSidebarMenuLinks } from "./core";
import type { TSidebarMenuItem } from "./types";

export function useSidebarMenu(): TSidebarMenuItem[] {
  return [
    coreSidebarMenuLinks.general,
    coreSidebarMenuLinks.email,
    coreSidebarMenuLinks["notification-channels"],
    coreSidebarMenuLinks.billing,
    coreSidebarMenuLinks["plans-access"],
    coreSidebarMenuLinks.workflow,
    coreSidebarMenuLinks.authentication,
    coreSidebarMenuLinks["access-policy"],
    coreSidebarMenuLinks.workspace,
    coreSidebarMenuLinks.ai,
    coreSidebarMenuLinks["ai-workers"],
    coreSidebarMenuLinks["ai-quota"],
    coreSidebarMenuLinks.image,
  ];
}
