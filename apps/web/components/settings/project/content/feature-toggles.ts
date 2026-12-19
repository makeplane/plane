/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IProject } from "@plane/types";

export type TProjectFeatureToggle = {
  /** project field the switch writes to */
  property: keyof IProject;
  /** i18n key of the box title */
  titleKey: string;
  /** i18n key of the one-line description */
  descriptionKey: string;
};

/**
 * The switches shown on the project "Feature Settings" page, in display order.
 * Modules is not here on purpose: its switch lives on the Modules page, next to the hierarchy levels.
 */
export const PROJECT_FEATURE_TOGGLES: TProjectFeatureToggle[] = [
  {
    property: "cycle_view",
    titleKey: "project_settings.features.cycles.toggle_title",
    descriptionKey: "project_settings.features.cycles.toggle_description",
  },
  {
    property: "issue_views_view",
    titleKey: "project_settings.features.views.toggle_title",
    descriptionKey: "project_settings.features.views.toggle_description",
  },
  {
    property: "page_view",
    titleKey: "project_settings.features.pages.toggle_title",
    descriptionKey: "project_settings.features.pages.toggle_description",
  },
  {
    property: "inbox_view",
    titleKey: "project_settings.features.intake.toggle_title",
    descriptionKey: "project_settings.features.intake.toggle_description",
  },
  {
    property: "mindmap_view",
    titleKey: "project_settings.features.mindmap.toggle_title",
    descriptionKey: "project_settings.features.mindmap.toggle_description",
  },
];
