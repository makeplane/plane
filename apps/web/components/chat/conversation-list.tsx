/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { useTranslation } from "@plane/i18n";
import type { TChatConversation } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { useChat } from "@/hooks/store/use-chat";
// local
import { ChatUnreadBadge } from "./unread-badge";
import { useChatNames } from "./use-chat-names";

type Props = { workspaceSlug: string; activeId?: string };

const recentFirst = (a: TChatConversation, b: TChatConversation) =>
  (b.last_message_at ?? "").localeCompare(a.last_message_at ?? "");

export const ChatConversationList = observer(function ChatConversationList({ workspaceSlug, activeId }: Props) {
  const { t } = useTranslation();
  const chat = useChat();
  const { conversationName } = useChatNames();

  const sections = [
    {
      key: "workspace",
      title: t("chat.workspace_section"),
      rows: chat.conversations.filter((c) => c.kind === "workspace"),
    },
    {
      key: "project",
      title: t("chat.projects_section"),
      rows: chat.conversations
        .filter((c) => c.kind === "project")
        // oxlint-disable-next-line unicorn/no-array-sort -- a copy made by filter
        .sort((a, b) => conversationName(a).localeCompare(conversationName(b))),
    },
    {
      key: "private",
      title: t("chat.private_section"),
      // oxlint-disable-next-line unicorn/no-array-sort -- a copy made by filter
      rows: chat.conversations.filter((c) => c.kind === "private").sort(recentFirst),
    },
  ];

  if (!chat.isLoaded) return <p className="p-4 text-center text-body-xs-regular text-tertiary">{t("chat.loading")}</p>;

  return (
    <nav className="flex flex-col gap-3 p-2">
      {sections
        .filter((section) => section.rows.length > 0)
        .map((section) => (
          <div key={section.key}>
            <h3 className="px-2 py-1 text-caption-sm-medium text-tertiary">{section.title}</h3>
            <ul>
              {section.rows.map((row) => (
                <li key={row.id}>
                  <Link
                    href={`/${workspaceSlug}/chat/${row.id}`}
                    aria-current={row.id === activeId ? "page" : undefined}
                    className={cn(
                      "flex items-center gap-2 rounded-md px-2 py-1.5 text-body-xs-regular text-secondary hover:bg-layer-1",
                      { "bg-layer-1 text-primary": row.id === activeId }
                    )}
                  >
                    <span className="truncate">{conversationName(row)}</span>
                    <ChatUnreadBadge count={row.unread_count} />
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
    </nav>
  );
});
