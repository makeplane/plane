/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { WorkItemTemplatesRoot } from "@/components/work-item-templates/root";
// local imports
import type { Route } from "./+types/page";

export default function WorkItemTemplatesPage({ params }: Route.ComponentProps) {
  return <WorkItemTemplatesRoot workspaceSlug={params.workspaceSlug} />;
}
