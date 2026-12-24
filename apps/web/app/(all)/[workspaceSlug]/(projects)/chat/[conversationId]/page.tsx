/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// components
import { ChatRoot } from "@/components/chat/root";
import type { Route } from "./+types/page";

function ChatConversationPage({ params }: Route.ComponentProps) {
  return <ChatRoot workspaceSlug={params.workspaceSlug} conversationId={params.conversationId} />;
}

export default observer(ChatConversationPage);
