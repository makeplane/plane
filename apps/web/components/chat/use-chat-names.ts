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
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser } from "@/hooks/store/user";

// the name comes first, so it survives when a narrow list cuts the text
const groupName = (owner: string | undefined, label: string) => (owner ? `${owner} – ${label}` : label);

/** How people and conversations are called on screen. */
export function useChatNames() {
  const { t } = useTranslation();
  const { getUserDetails } = useMember();
  const { getPartialProjectById } = useProject();
  const { currentWorkspace } = useWorkspace();
  const { data: currentUser } = useUser();

  const personName = (userId: string | null | undefined) => (userId && getUserDetails(userId)?.display_name) || "—";

  const workspaceChatName = () => groupName(currentWorkspace?.name, t("chat.workspace_chat"));
  const projectChatName = (projectId: string | null | undefined) =>
    groupName(getPartialProjectById(projectId)?.name, t("chat.project_chat"));

  const conversationName = (conversation: TChatConversation) => {
    if (conversation.kind === "workspace") return workspaceChatName();
    if (conversation.kind === "project") return projectChatName(conversation.project_id);
    if (conversation.name) return conversation.name;
    const others = conversation.member_ids.filter((id) => id !== currentUser?.id);
    return others.map(personName).join("، ") || personName(currentUser?.id);
  };

  return { personName, conversationName, workspaceChatName, projectChatName, currentUserId: currentUser?.id };
}

const locale = () => document.documentElement.lang || undefined;

export const formatChatClock = (value: string) =>
  new Intl.DateTimeFormat(locale(), { hour: "2-digit", minute: "2-digit" }).format(new Date(value));

const midnight = (day: Date) => new Date(day.getFullYear(), day.getMonth(), day.getDate()).getTime();
const DAY_MS = 24 * 60 * 60 * 1000;

/** "today", "yesterday" or the date, in the language of the page. */
export function formatChatDay(value: string, now = new Date()): string {
  const date = new Date(value);
  const daysAgo = Math.round((midnight(now) - midnight(date)) / DAY_MS);
  if (daysAgo === 0 || daysAgo === 1)
    return new Intl.RelativeTimeFormat(locale(), { numeric: "auto" }).format(-daysAgo, "day");
  return new Intl.DateTimeFormat(locale(), {
    month: "long",
    day: "numeric",
    year: date.getFullYear() === now.getFullYear() ? undefined : "numeric",
  }).format(date);
}

export const formatChatTime = (value: string) =>
  new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
