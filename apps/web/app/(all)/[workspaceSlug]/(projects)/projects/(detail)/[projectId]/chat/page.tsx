/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
// components
import { ProjectChat } from "@/components/chat/project-chat";
import { PageHead } from "@/components/core/page-title";
import type { Route } from "./+types/page";

function ProjectChatPage({ params }: Route.ComponentProps) {
  const { t } = useTranslation();
  return (
    <>
      <PageHead title={t("chat.project_chat")} />
      <ProjectChat workspaceSlug={params.workspaceSlug} projectId={params.projectId} />
    </>
  );
}

export default observer(ProjectChatPage);
