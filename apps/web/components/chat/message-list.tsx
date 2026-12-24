/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useRef } from "react";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import type { TChatConversation } from "@plane/types";
// hooks
import { useChat } from "@/hooks/store/use-chat";
// local
import { ChatMessageItem } from "./message-item";

/** How close to an edge counts as being at it. */
const EDGE_PX = 80;

type Props = {
  workspaceSlug: string;
  conversation: TChatConversation;
  /** a message to open the history at, from a notification */
  targetId?: string;
};

export const ChatMessageList = observer(function ChatMessageList(props: Props) {
  const { workspaceSlug, conversation, targetId } = props;
  const { t } = useTranslation();
  const chat = useChat();
  const scrollRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLUListElement>(null);
  const atBottom = useRef(!targetId);
  // distance from the bottom to hold while older messages are put above
  const holdFromBottom = useRef<number | null>(null);
  const isLoading = useRef(false);
  const scrolledToTarget = useRef<string | undefined>(undefined);

  const messages = chat.messages[conversation.id];
  const page = chat.pages[conversation.id];
  const isListShown = !!messages;

  useEffect(() => {
    atBottom.current = !targetId;
    scrolledToTarget.current = undefined;
    void chat
      .fetchMessages(workspaceSlug, conversation.id, targetId ? { around: targetId } : undefined)
      .catch((error) => console.error("Failed to load the chat", error));
  }, [chat, workspaceSlug, conversation.id, targetId]);

  // editors render after the list does, so the position follows the content's height
  const keepPosition = useCallback(() => {
    const view = scrollRef.current;
    if (!view) return;
    if (targetId && scrolledToTarget.current !== targetId) {
      const target = document.getElementById(`chat-message-${targetId}`);
      if (!target) return;
      scrolledToTarget.current = targetId;
      target.scrollIntoView({ block: "center" });
    } else if (atBottom.current) view.scrollTop = view.scrollHeight;
    else if (holdFromBottom.current !== null) view.scrollTop = view.scrollHeight - holdFromBottom.current;
  }, [targetId]);

  useEffect(() => {
    const content = contentRef.current;
    if (!content) return;
    const observerOfSize = new ResizeObserver(keepPosition);
    observerOfSize.observe(content);
    return () => observerOfSize.disconnect();
  }, [keepPosition, isListShown]);

  const load = async (cursor: { before: string } | { after: string }) => {
    if (isLoading.current) return;
    isLoading.current = true;
    try {
      await chat.fetchMessages(workspaceSlug, conversation.id, cursor);
    } catch (error) {
      console.error("Failed to load more messages", error);
    } finally {
      isLoading.current = false;
    }
  };

  const handleScroll = () => {
    const view = scrollRef.current;
    if (!view || !messages?.length) return;
    const fromBottom = view.scrollHeight - view.scrollTop - view.clientHeight;
    atBottom.current = fromBottom < EDGE_PX && !page?.hasMoreAfter;
    holdFromBottom.current = null;
    if (view.scrollTop < EDGE_PX && page?.hasMoreBefore) {
      holdFromBottom.current = view.scrollHeight - view.scrollTop;
      void load({ before: messages[0].id });
    } else if (fromBottom < EDGE_PX && page?.hasMoreAfter) {
      void load({ after: messages[messages.length - 1].id });
    }
  };

  return (
    <div ref={scrollRef} onScroll={handleScroll} className="min-h-0 flex-1 overflow-y-auto px-2 py-3">
      {!messages ? (
        <p className="p-4 text-center text-body-xs-regular text-tertiary">{t("chat.loading")}</p>
      ) : messages.length === 0 ? (
        <p className="p-4 text-center text-body-xs-regular text-tertiary">{t("chat.empty")}</p>
      ) : null}
      <ul ref={contentRef} className="flex flex-col gap-0.5">
        {messages?.map((message) => (
          <ChatMessageItem
            key={message.client_id + message.sender_id}
            workspaceSlug={workspaceSlug}
            conversation={conversation}
            message={message}
            isHighlighted={message.id === targetId}
          />
        ))}
      </ul>
    </div>
  );
});
