/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TChatConversation } from "@plane/types";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useUser } from "@/hooks/store/user";

/** How people and conversations are called on screen. */
export function useChatNames() {
  const { t } = useTranslation();
  const { getUserDetails } = useMember();
  const { getPartialProjectById } = useProject();
  const { data: currentUser } = useUser();

  const personName = (userId: string | null | undefined) => (userId && getUserDetails(userId)?.display_name) || "—";

  const conversationName = (conversation: TChatConversation) => {
    if (conversation.kind === "workspace") return t("chat.workspace_chat");
    if (conversation.kind === "project")
      return (conversation.project_id && getPartialProjectById(conversation.project_id)?.name) || "—";
    if (conversation.name) return conversation.name;
    const others = conversation.member_ids.filter((id) => id !== currentUser?.id);
    return others.map(personName).join("، ") || personName(currentUser?.id);
  };

  return { personName, conversationName, currentUserId: currentUser?.id };
}

export const formatChatTime = (value: string) =>
  new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
