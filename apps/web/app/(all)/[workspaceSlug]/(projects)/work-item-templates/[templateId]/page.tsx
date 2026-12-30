/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { WorkItemTemplateEditorRoot } from "@/components/work-item-templates/editor";
// local imports
import type { Route } from "./+types/page";

export default function WorkItemTemplatePage({ params }: Route.ComponentProps) {
  return (
    <WorkItemTemplateEditorRoot
      key={params.templateId}
      workspaceSlug={params.workspaceSlug}
      templateId={params.templateId}
    />
  );
}
