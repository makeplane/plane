/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import type { TChatConversation, TChatMessage } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { LiteTextEditor } from "@/components/editor/lite-text";
// hooks
import { useChat } from "@/hooks/store/use-chat";
import { useWorkspace } from "@/hooks/store/use-workspace";
// local
import { ChatAttachments } from "./attachments";
import { ChatAvatar } from "./avatar";
import { ChatComposer } from "./composer";
import { formatChatTime, useChatNames } from "./use-chat-names";

type Props = {
  workspaceSlug: string;
  conversation: TChatConversation;
  message: TChatMessage;
  isHighlighted: boolean;
};

export const ChatMessageItem = observer(function ChatMessageItem(props: Props) {
  const { workspaceSlug, conversation, message, isHighlighted } = props;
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

  return (
    <li
      id={`chat-message-${message.id}`}
      className={cn("group flex gap-2 rounded-md px-2 py-1.5", { "bg-accent-subtle": isHighlighted })}
    >
      <div className="pt-0.5">
        <ChatAvatar userId={message.sender_id} />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-2">
          <span className="text-body-xs-semibold text-primary">{personName(message.sender_id)}</span>
          <span className="text-caption-sm-regular text-tertiary">{formatChatTime(message.created_at)}</span>
          {message.edited_at && !message.is_removed && (
            <span className="text-caption-sm-regular text-tertiary">({t("chat.edited")})</span>
          )}
          {(canEdit || canDelete) && !isEditing && (
            <span className="ms-auto flex gap-1 md:invisible md:group-focus-within:visible md:group-hover:visible">
              {canEdit && (
                <Button
                  variant="ghost"
                  size="sm"
                  stretch="auto"
                  label={t("chat.edit")}
                  onClick={() => setIsEditing(true)}
                />
              )}
              {canDelete && (
                <Button
                  variant="ghost"
                  size="sm"
                  stretch="auto"
                  label={isConfirming ? t("chat.confirm_delete") : t("chat.delete")}
                  onBlur={() => setIsConfirming(false)}
                  onClick={() => {
                    if (!isConfirming) return setIsConfirming(true);
                    void chat.remove(workspaceSlug, message).catch(report);
                  }}
                />
              )}
            </span>
          )}
        </div>

        {message.is_removed ? (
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
        ) : (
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
        )}

        {!message.is_removed && (
          <ChatAttachments
            workspaceSlug={workspaceSlug}
            conversationId={conversation.id}
            files={message.attachments ?? []}
          />
        )}

        {message.status === "sending" && (
          <span className="text-caption-sm-regular text-tertiary">{t("chat.sending")}</span>
        )}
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
    </li>
  );
});
