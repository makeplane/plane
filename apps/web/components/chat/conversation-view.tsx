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
  const { conversationName } = useChatNames();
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
    <section className="flex h-full min-h-0 min-w-0 flex-1 flex-col">
      <header className="flex items-center gap-2 border-b border-subtle px-3 py-2">
        {backHref && (
          <Link href={backHref} className="text-body-xs-medium text-secondary md:hidden">
            {t("chat.back")}
          </Link>
        )}
        <h2 className="min-w-0 truncate text-body-sm-semibold text-primary">{conversationName(conversation)}</h2>
        <span className="ms-auto flex shrink-0 gap-1">
          <Button
            variant="ghost"
            size="sm"
            stretch="auto"
            label={t("chat.member_count", { count: conversation.member_ids.length })}
            onClick={() => setIsMembersOpen(true)}
          />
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
      <footer className="border-t border-subtle p-3">
        {conversation.can_post ? (
          <ChatComposer
            key={conversation.id}
            workspaceSlug={workspaceSlug}
            conversation={conversation}
            editorId={`chat-new-${conversation.id}`}
            submitLabel={t("chat.send")}
            allowFiles
            onSubmit={(html, files) => void chat.send(workspaceSlug, conversation.id, html, files).catch(report)}
          />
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
