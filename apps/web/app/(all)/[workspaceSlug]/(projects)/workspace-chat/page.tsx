/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// components
import { WorkspaceChat } from "@/components/chat/project-chat";
import { useChatNames } from "@/components/chat/use-chat-names";
import { PageHead } from "@/components/core/page-title";
import type { Route } from "./+types/page";

function WorkspaceChatPage({ params }: Route.ComponentProps) {
  const { workspaceChatName } = useChatNames();
  return (
    <>
      <PageHead title={workspaceChatName()} />
      <WorkspaceChat workspaceSlug={params.workspaceSlug} />
    </>
  );
}

export default observer(WorkspaceChatPage);
