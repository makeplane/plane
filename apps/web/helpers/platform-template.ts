/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { DESIGN_SYSTEM_TEMPLATES } from "@/helpers/design-system-templates";
import type { TDesignSystemTemplateId } from "@/helpers/design-system-templates";

/**
 * UI kit templates the user can pick for the whole platform. For now only these two are enabled;
 * the other design-system templates stay on the design-system page only.
 */
export const PLATFORM_TEMPLATE_IDS = ["default", "modern"] as const satisfies readonly TDesignSystemTemplateId[];

export type TPlatformTemplateId = (typeof PLATFORM_TEMPLATE_IDS)[number];

export const DEFAULT_PLATFORM_TEMPLATE: TPlatformTemplateId = "default";

/** Separate from the design-system page key, so the design-system page keeps its own choice. */
export const PLATFORM_TEMPLATE_STORAGE_KEY = "plane-platform-template";

export function isPlatformTemplateId(value: unknown): value is TPlatformTemplateId {
  return PLATFORM_TEMPLATE_IDS.some((id) => id === value);
}

/** The enabled templates, in the order of the design-system list, with their labels. */
export function getPlatformTemplateOptions(): { id: TPlatformTemplateId; label: string; description: string }[] {
  return DESIGN_SYSTEM_TEMPLATES.flatMap((template) =>
    isPlatformTemplateId(template.id)
      ? [{ id: template.id, label: template.label, description: template.description }]
      : []
  );
}

/** Reads the saved choice. Falls back to the default when nothing valid is stored or storage is unavailable. */
export function getStoredPlatformTemplate(): TPlatformTemplateId {
  if (typeof window === "undefined") return DEFAULT_PLATFORM_TEMPLATE;
  try {
    const stored = window.localStorage.getItem(PLATFORM_TEMPLATE_STORAGE_KEY);
    return isPlatformTemplateId(stored) ? stored : DEFAULT_PLATFORM_TEMPLATE;
  } catch {
    return DEFAULT_PLATFORM_TEMPLATE;
  }
}

/** Sets `data-ds-template` on the document root; the overrides in styles/design-system-templates.css read it. */
export function applyPlatformTemplate(template: TPlatformTemplateId): void {
  if (typeof document === "undefined") return;
  document.documentElement.setAttribute("data-ds-template", template);
}

/** Saves the choice and applies it right away. */
export function savePlatformTemplate(template: TPlatformTemplateId): void {
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(PLATFORM_TEMPLATE_STORAGE_KEY, template);
    } catch {
      // Storage can be blocked; the template still applies for this page view.
    }
  }
  applyPlatformTemplate(template);
}
