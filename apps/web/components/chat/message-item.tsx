/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { Button } from "@makeplane/propel/components/button";
import { ClockOutline, DeleteOutline, EditOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import type { TChatConversation, TChatMessage } from "@plane/types";
import { cn, isCommentEmpty } from "@plane/utils";
// components
import { LiteTextEditor } from "@/components/editor/lite-text";
// hooks
import { useChat } from "@/hooks/store/use-chat";
import { useWorkspace } from "@/hooks/store/use-workspace";
// local
import { ChatAttachments } from "./attachments";
import { ChatAvatar } from "./avatar";
import { ChatComposer } from "./composer";
import { onlyEmojis, stickerOf } from "./stickers";
import { formatChatClock, useChatNames } from "./use-chat-names";

type Props = {
  workspaceSlug: string;
  conversation: TChatConversation;
  message: TChatMessage;
  isHighlighted: boolean;
  /** first and last of what this person wrote in a row */
  isFirst: boolean;
  isLast: boolean;
};

export const ChatMessageItem = observer(function ChatMessageItem(props: Props) {
  const { workspaceSlug, conversation, message, isHighlighted, isFirst, isLast } = props;
  const { t } = useTranslation();
  const chat = useChat();
  const { getWorkspaceBySlug } = useWorkspace();
  const { personName, currentUserId } = useChatNames();
  const [isEditing, setIsEditing] = useState(false);
  const [isConfirming, setIsConfirming] = useState(false);

  const isMine = message.sender_id === currentUserId;
  const isSettled = !message.status && !message.is_removed && conversation.can_post;
  const canEdit = isSettled && isMine;
  const canDelete = isSettled && (isMine || conversation.can_moderate);

  const report = (error: unknown) => {
    console.error("Chat action failed", error);
    setToast({ type: "error", title: t("chat.error"), message: "" });
  };

  const showsPeople = !isMine && !conversation.is_direct;
  const emojis = message.is_removed || message.attachments?.length ? [] : onlyEmojis(message.body_html);
  const sticker = emojis.length === 1 ? stickerOf(emojis[0]) : undefined;
  const isBare = emojis.length > 0 && !isEditing;

  const text = message.is_removed ? (
    <p className="text-body-xs-regular text-tertiary italic">{t("chat.removed")}</p>
  ) : isEditing ? (
    <ChatComposer
      workspaceSlug={workspaceSlug}
      conversation={conversation}
      editorId={`chat-edit-${message.id}`}
      initialValue={message.body_html}
      submitLabel={t("chat.save")}
      hasFiles={!!message.attachments?.length}
      onCancel={() => setIsEditing(false)}
      onSubmit={(html) => {
        setIsEditing(false);
        void chat.edit(workspaceSlug, message, html).catch(report);
      }}
    />
  ) : sticker ? (
    <img src={sticker} alt={emojis[0]} className="chat-pop size-16" />
  ) : isBare ? (
    <p className="chat-pop py-1 text-[2rem] leading-tight">{emojis.join("")}</p>
  ) : isCommentEmpty(message.body_html) ? null : (
    <LiteTextEditor
      // a read only editor does not follow its value, so an edit remounts it
      key={message.edited_at ?? "new"}
      editable={false}
      id={`chat-${message.client_id}`}
      workspaceId={getWorkspaceBySlug(workspaceSlug)?.id ?? ""}
      workspaceSlug={workspaceSlug}
      projectId={conversation.project_id ?? undefined}
      initialValue={message.body_html}
      variant="none"
      parentClassName="border-0 p-0"
      containerClassName="!p-0"
      displayConfig={{ fontSize: "small-font" }}
    />
  );

  return (
    <li
      id={`chat-message-${message.id}`}
      data-side={isMine ? "mine" : "theirs"}
      className={cn("group flex items-end gap-2", isFirst ? "mt-2" : "mt-0.5", { "justify-end": isMine })}
    >
      {showsPeople && (
        <div className="w-8 shrink-0">{isLast && <ChatAvatar userId={message.sender_id} size="md" />}</div>
      )}
      <div
        className={cn("order-1 max-w-[85%] min-w-0 rounded-2xl text-primary md:max-w-[70%]", {
          "w-full": isEditing,
          "px-3 py-1.5 shadow-raised-100": !isBare,
          "chat-mine": isMine && !isBare,
          "bg-surface-1": !isMine && !isBare,
          // the last bubble of a group points at its writer
          "rounded-ee-sm": isMine && isLast,
          "rounded-es-sm": !isMine && isLast,
          "ring-2 ring-accent-strong": isHighlighted,
        })}
      >
        {showsPeople && isFirst && (
          <p dir="auto" className="text-body-xs-semibold text-accent-primary">
            {personName(message.sender_id)}
          </p>
        )}
        {text}
        {!message.is_removed && (
          <ChatAttachments
            workspaceSlug={workspaceSlug}
            conversationId={conversation.id}
            files={message.attachments ?? []}
          />
        )}
        <p className="flex items-center justify-end gap-1 text-caption-sm-regular text-tertiary">
          {message.edited_at && !message.is_removed && <span>{t("chat.edited")}</span>}
          <time dateTime={message.created_at}>{formatChatClock(message.created_at)}</time>
          {isMine && message.status === "sending" && (
            <ClockOutline className="size-3" role="img" aria-label={t("chat.sending")} />
          )}
        </p>
        {message.status === "failed" && (
          <span className="flex items-center gap-2 text-caption-sm-regular text-danger-primary">
            {t("chat.failed")}
            <Button
              variant="ghost"
              size="sm"
              stretch="auto"
              label={t("chat.retry")}
              onClick={() => void chat.retry(workspaceSlug, message)}
            />
          </span>
        )}
      </div>
      {(canEdit || canDelete) && !isEditing && (
        <span
          className={cn(
            "flex shrink-0 items-center md:invisible md:group-focus-within:visible md:group-hover:visible",
            isMine ? "order-0" : "order-2"
          )}
        >
          {canEdit && !sticker && (
            <button
              type="button"
              aria-label={t("chat.edit")}
              title={t("chat.edit")}
              onClick={() => setIsEditing(true)}
              className="grid size-7 place-items-center rounded-full text-tertiary hover:bg-surface-1 hover:text-primary"
            >
              <EditOutline className="size-4" />
            </button>
          )}
          {canDelete && (
            <button
              type="button"
              aria-label={isConfirming ? t("chat.confirm_delete") : t("chat.delete")}
              title={isConfirming ? t("chat.confirm_delete") : t("chat.delete")}
              onBlur={() => setIsConfirming(false)}
              onClick={() => {
                if (!isConfirming) return setIsConfirming(true);
                void chat.remove(workspaceSlug, message).catch(report);
              }}
              className={cn(
                "flex h-7 min-w-7 items-center justify-center gap-1 rounded-full px-1.5 hover:bg-surface-1",
                {
                  "text-tertiary hover:text-primary": !isConfirming,
                  "bg-surface-1 text-danger-primary": isConfirming,
                }
              )}
            >
              <DeleteOutline className="size-4" />
              {isConfirming && <span className="text-caption-sm-medium">{t("chat.confirm_delete")}</span>}
            </button>
          )}
        </span>
      )}
    </li>
  );
});
