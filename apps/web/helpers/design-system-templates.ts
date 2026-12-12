/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * UI kit templates for the design system. A template is a set of propel token overrides,
 * applied by setting `data-ds-template` on the document root. The CSS for each template lives in
 * apps/web/styles/design-system-templates.css, keyed by the same id.
 */
export const DESIGN_SYSTEM_TEMPLATES = [
  {
    id: "default",
    label: "Projia (default)",
    description: "The current Projia tokens, unchanged.",
  },
  {
    id: "modern",
    label: "Modern",
    description: "ClickUp-inspired: purple accent, Plus Jakarta Sans headings, rounder controls.",
  },
] as const;

export type TDesignSystemTemplateId = (typeof DESIGN_SYSTEM_TEMPLATES)[number]["id"];

export const DEFAULT_DESIGN_SYSTEM_TEMPLATE: TDesignSystemTemplateId = "default";

export const DESIGN_SYSTEM_TEMPLATE_STORAGE_KEY = "plane-design-system-template";

export function isDesignSystemTemplateId(value: unknown): value is TDesignSystemTemplateId {
  return DESIGN_SYSTEM_TEMPLATES.some((template) => template.id === value);
}
