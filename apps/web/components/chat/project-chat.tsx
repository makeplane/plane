/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
// hooks
import { useChat } from "@/hooks/store/use-chat";
// local
import { ChatConversationView } from "./conversation-view";

/** The chat of one project, opened from the project's menu. */
export const ProjectChat = observer(function ProjectChat(props: { workspaceSlug: string; projectId: string }) {
  const { workspaceSlug, projectId } = props;
  const { t } = useTranslation();
  const chat = useChat();
  const conversation = chat.projectConversation(projectId);
  const isMissing = !conversation;

  // the list may be older than the project: the server makes its chat when the list is read
  useEffect(() => {
    if (isMissing) void chat.fetchConversations(workspaceSlug).catch((error) => console.error(error));
  }, [chat, workspaceSlug, projectId, isMissing]);

  if (!conversation) return <p className="p-8 text-center text-body-xs-regular text-tertiary">{t("chat.loading")}</p>;

  return (
    <div className="flex h-full min-h-0 w-full">
      <ChatConversationView workspaceSlug={workspaceSlug} conversation={conversation} />
    </div>
  );
});
