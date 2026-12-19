/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TDesignSystemTemplateId } from "@/helpers/design-system-templates";

/**
 * The UI kit template of the whole platform. It is not a user choice: the platform is always Modern
 * (the app rail with the Home, Work Spaces, Teams and Projects hubs).
 */
export const PLATFORM_TEMPLATE = "modern" as const satisfies TDesignSystemTemplateId;

/** Sets `data-ds-template` on the document root; the overrides in styles/design-system-templates.css read it. */
export function applyPlatformTemplate(): void {
  if (typeof document === "undefined") return;
  document.documentElement.setAttribute("data-ds-template", PLATFORM_TEMPLATE);
}
