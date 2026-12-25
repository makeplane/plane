/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import type { TChatConversation } from "@plane/types";
// hooks
import { useChat } from "@/hooks/store/use-chat";
// local
import { ChatAvatar } from "./avatar";
import { ChatComposer } from "./composer";
import { ChatMembersModal } from "./members-modal";
import { ChatMessageList } from "./message-list";
import { useChatNames } from "./use-chat-names";

type Props = {
  workspaceSlug: string;
  conversation: TChatConversation;
  targetId?: string;
  /** where the list is, on a narrow screen */
  backHref?: string;
};

export const ChatConversationView = observer(function ChatConversationView(props: Props) {
  const { workspaceSlug, conversation, targetId, backHref } = props;
  const { t } = useTranslation();
  const chat = useChat();
  const { conversationName, currentUserId } = useChatNames();
  const title = conversationName(conversation);
  const other = conversation.is_direct ? conversation.member_ids.find((id) => id !== currentUserId) : undefined;
  const [isMembersOpen, setIsMembersOpen] = useState(false);

  useEffect(() => {
    chat.setActive(conversation.id);
    return () => chat.setActive(undefined);
  }, [chat, conversation.id]);

  // read while it is on screen, including what arrives while open
  useEffect(() => {
    const read = () => {
      if (document.visibilityState === "visible" && chat.unreadOf(conversation.id) > 0)
        void chat.markRead(workspaceSlug, conversation.id).catch((error) => console.error(error));
    };
    read();
    document.addEventListener("visibilitychange", read);
    return () => document.removeEventListener("visibilitychange", read);
  }, [chat, workspaceSlug, conversation.id, conversation.unread_count]);

  const report = (error: unknown) => {
    console.error("Chat action failed", error);
    setToast({ type: "error", title: t("chat.error"), message: "" });
  };

  return (
    <section className="chat-view flex h-full min-h-0 min-w-0 flex-1 flex-col">
      <header className="flex items-center gap-3 border-b border-subtle bg-surface-1 px-4 py-2">
        {backHref && (
          <Link href={backHref} className="text-body-xs-medium text-secondary md:hidden">
            {t("chat.back")}
          </Link>
        )}
        {other ? (
          <ChatAvatar userId={other} size="md" />
        ) : (
          <span
            aria-hidden
            className="grid size-9 shrink-0 place-items-center rounded-full bg-accent-primary text-body-sm-semibold text-on-color"
          >
            {Array.from(title)[0]?.toUpperCase()}
          </span>
        )}
        <div className="min-w-0">
          <h2 dir="auto" className="truncate text-body-sm-semibold text-primary">
            {title}
          </h2>
          <button
            type="button"
            onClick={() => setIsMembersOpen(true)}
            className="block text-caption-sm-regular text-tertiary hover:text-accent-primary"
          >
            {t("chat.member_count", { count: conversation.member_ids.length })}
          </button>
        </div>
        <span className="ms-auto flex shrink-0 gap-1">
          <Button
            variant="ghost"
            size="sm"
            stretch="auto"
            label={conversation.muted ? t("chat.unmute") : t("chat.mute")}
            onClick={() => void chat.setMuted(workspaceSlug, conversation.id, !conversation.muted).catch(report)}
          />
        </span>
      </header>
      <ChatMessageList
        key={conversation.id}
        workspaceSlug={workspaceSlug}
        conversation={conversation}
        targetId={targetId}
      />
      <footer className="border-t border-subtle bg-surface-1 px-3 py-2 md:px-6">
        {conversation.can_post ? (
          <div className="mx-auto w-full max-w-4xl">
            <ChatComposer
              key={conversation.id}
              workspaceSlug={workspaceSlug}
              conversation={conversation}
              editorId={`chat-new-${conversation.id}`}
              submitLabel={t("chat.send")}
              allowFiles
              onSubmit={(html, files) => void chat.send(workspaceSlug, conversation.id, html, files).catch(report)}
            />
          </div>
        ) : (
          <p className="text-center text-body-xs-regular text-tertiary">{t("chat.read_only")}</p>
        )}
      </footer>
      <ChatMembersModal
        workspaceSlug={workspaceSlug}
        conversation={conversation}
        isOpen={isMembersOpen}
        onClose={() => setIsMembersOpen(false)}
      />
    </section>
  );
});
