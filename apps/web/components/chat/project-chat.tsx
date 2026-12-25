/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import type { TChatConversation } from "@plane/types";
// hooks
import { useChat } from "@/hooks/store/use-chat";
// local
import { ChatConversationView } from "./conversation-view";

/** The chat of one project, opened from the project's menu. */
export const ProjectChat = observer(function ProjectChat(props: { workspaceSlug: string; projectId: string }) {
  const chat = useChat();
  return <GroupChat workspaceSlug={props.workspaceSlug} conversation={chat.projectConversation(props.projectId)} />;
});

/** The chat of the whole workspace, opened from the Workspace group of the menu. */
export const WorkspaceChat = observer(function WorkspaceChat(props: { workspaceSlug: string }) {
  const chat = useChat();
  return <GroupChat workspaceSlug={props.workspaceSlug} conversation={chat.workspaceConversation} />;
});

type GroupChatProps = { workspaceSlug: string; conversation: TChatConversation | undefined };

/** A group chat shown where the person already is, beside the menu. */
const GroupChat = observer(function GroupChat({ workspaceSlug, conversation }: GroupChatProps) {
  const { t } = useTranslation();
  const chat = useChat();
  const isMissing = !conversation;

  // the list may be older than the project: the server makes its chat when the list is read
  useEffect(() => {
    if (isMissing) void chat.fetchConversations(workspaceSlug).catch((error) => console.error(error));
  }, [chat, workspaceSlug, isMissing]);

  if (!conversation) return <p className="p-8 text-center text-body-xs-regular text-tertiary">{t("chat.loading")}</p>;

  return (
    <div className="flex h-full min-h-0 w-full">
      <ChatConversationView key={conversation.id} workspaceSlug={workspaceSlug} conversation={conversation} />
    </div>
  );
});
