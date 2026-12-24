/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useRouter } from "next/navigation";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import type { TChatNotification } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { useChat } from "@/hooks/store/use-chat";
// local
import { ChatAvatar } from "./avatar";
import { formatChatTime, useChatNames } from "./use-chat-names";

const TITLES = { mention: "chat.mentioned", message: "chat.messaged", invite: "chat.invited" } as const;

const report = (error: unknown) => console.error("Failed to mark chat notifications", error);

export const ChatNotificationList = observer(function ChatNotificationList({
  workspaceSlug,
}: {
  workspaceSlug: string;
}) {
  const { t } = useTranslation();
  const router = useRouter();
  const chat = useChat();
  const { personName, conversationName } = useChatNames();

  const open = (row: TChatNotification) => {
    void chat.markNotificationsRead(workspaceSlug, [row.id]).catch(report);
    const message = row.message_id ? `?message=${row.message_id}` : "";
    router.push(`/${workspaceSlug}/chat/${row.conversation_id}${message}`);
  };

  if (!chat.notifications.length)
    return <p className="p-4 text-center text-body-xs-regular text-tertiary">{t("chat.no_notifications")}</p>;

  return (
    <div className="flex flex-col gap-1 p-2">
      {chat.unreadNotifications > 0 && (
        <Button
          variant="ghost"
          size="sm"
          stretch="auto"
          label={t("chat.mark_all_read")}
          onClick={() => void chat.markNotificationsRead(workspaceSlug).catch(report)}
        />
      )}
      <ul>
        {chat.notifications.map((row) => {
          const conversation = chat.getConversation(row.conversation_id);
          return (
            <li key={row.id}>
              <button
                type="button"
                onClick={() => open(row)}
                className={cn("flex w-full gap-2 rounded-md px-2 py-1.5 text-start hover:bg-layer-1", {
                  "bg-accent-subtle": !row.read_at,
                })}
              >
                <ChatAvatar userId={row.actor_id ?? ""} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-body-xs-medium text-primary">
                    {t(TITLES[row.kind], { name: personName(row.actor_id) })}
                  </span>
                  {row.preview && (
                    <span className="block truncate text-body-xs-regular text-secondary">{row.preview}</span>
                  )}
                  <span className="block text-caption-sm-regular text-tertiary">
                    {conversation ? `${conversationName(conversation)} · ` : ""}
                    {formatChatTime(row.created_at)}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
});
