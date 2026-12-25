/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useSearchParams } from "next/navigation";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// components
import { SidebarQuickActions } from "@/components/workspace/sidebar/quick-actions";
// hooks
import { useChat } from "@/hooks/store/use-chat";
// local
import { ChatConversationList } from "./conversation-list";
import { ChatConversationView } from "./conversation-view";
import { NewChatModal } from "./new-chat-modal";
import { ChatNotificationList } from "./notification-list";
import { ChatUnreadBadge } from "./unread-badge";

type Props = { workspaceSlug: string; conversationId?: string };

/** The chat screen: the list and the open conversation; one at a time on a narrow screen. */
export const ChatRoot = observer(function ChatRoot({ workspaceSlug, conversationId }: Props) {
  const { t } = useTranslation();
  const chat = useChat();
  const searchParams = useSearchParams();
  const [tab, setTab] = useState<"conversations" | "notifications">("conversations");
  const [isNewOpen, setIsNewOpen] = useState(false);
  const conversation = conversationId ? chat.getConversation(conversationId) : undefined;

  const tabs = [
    { key: "conversations" as const, label: t("chat.conversations"), count: 0 },
    { key: "notifications" as const, label: t("chat.notifications"), count: chat.unreadNotifications },
  ];

  return (
    <div className="flex h-full min-h-0 w-full">
      <aside
        className={cn("flex min-h-0 w-full shrink-0 flex-col border-subtle md:w-72 md:border-e", {
          "hidden md:flex": conversationId,
        })}
      >
        <div className="flex flex-col gap-2 p-2 pb-0">
          <SidebarQuickActions />
          <button
            type="button"
            onClick={() => setIsNewOpen(true)}
            className="w-full rounded-md border border-accent-strong px-2 py-1.5 text-body-xs-medium text-accent-primary hover:bg-accent-subtle"
          >
            {t("chat.new_chat")}
          </button>
        </div>
        <div className="flex items-center gap-1 border-b border-subtle p-2">
          {tabs.map((item) => (
            <button
              key={item.key}
              type="button"
              aria-pressed={tab === item.key}
              onClick={() => setTab(item.key)}
              className={cn("flex items-center gap-1 rounded-md px-2 py-1 text-body-xs-medium text-secondary", {
                "bg-layer-1 text-primary": tab === item.key,
              })}
            >
              {item.label}
              <ChatUnreadBadge count={item.count} />
            </button>
          ))}
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {tab === "conversations" ? (
            <ChatConversationList workspaceSlug={workspaceSlug} activeId={conversationId} />
          ) : (
            <ChatNotificationList workspaceSlug={workspaceSlug} />
          )}
        </div>
      </aside>

      <div className={cn("min-h-0 min-w-0 flex-1", { "hidden md:block": !conversationId })}>
        {conversation ? (
          <ChatConversationView
            workspaceSlug={workspaceSlug}
            conversation={conversation}
            targetId={searchParams.get("message") ?? undefined}
            backHref={`/${workspaceSlug}/chat`}
          />
        ) : (
          <p className="p-8 text-center text-body-xs-regular text-tertiary">
            {conversationId && !chat.isLoaded ? t("chat.loading") : t("chat.select_chat")}
          </p>
        )}
      </div>
      <NewChatModal workspaceSlug={workspaceSlug} isOpen={isNewOpen} onClose={() => setIsNewOpen(false)} />
    </div>
  );
});
