/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// components
import { ProjectChat } from "@/components/chat/project-chat";
import type { Route } from "./+types/page";

function ProjectChatPage({ params }: Route.ComponentProps) {
  return <ProjectChat workspaceSlug={params.workspaceSlug} projectId={params.projectId} />;
}

export default observer(ProjectChatPage);
