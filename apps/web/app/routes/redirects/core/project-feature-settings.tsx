/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { redirect } from "react-router";
import type { Route } from "./+types/project-feature-settings";

// The cycles / views / pages / intake feature pages were merged into "Feature Settings".
export const clientLoader = ({ params }: Route.ClientLoaderArgs) => {
  const { workspaceSlug, projectId } = params;
  throw redirect(`/${workspaceSlug}/settings/projects/${projectId}/features/settings/`);
};

export default function ProjectFeatureSettingsRedirect() {
  return null;
}
