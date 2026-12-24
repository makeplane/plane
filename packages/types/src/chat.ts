/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TChatKind = "workspace" | "project" | "private";

export type TChatConversation = {
  id: string;
  kind: TChatKind;
  project_id: string | null;
  name: string;
  owner_id: string | null;
  is_direct: boolean;
  member_ids: string[];
  unread_count: number;
  muted: boolean;
  last_message_at: string | null;
  can_post: boolean;
  can_moderate: boolean;
};

export type TChatAttachment = {
  id: string;
  name: string;
  size: number;
  content_type: string;
};

export type TChatMessage = {
  id: string;
  conversation_id: string;
  sender_id: string;
  body_html: string;
  client_id: string;
  created_at: string;
  edited_at: string | null;
  is_removed: boolean;
  attachments?: TChatAttachment[];
  /** only on a message this browser is still sending */
  status?: "sending" | "failed";
};

export type TChatMessagePage = {
  results: TChatMessage[];
  has_more_before: boolean;
  has_more_after: boolean;
};

export type TChatMessageCursor = { before: string } | { after: string } | { around: string };

export type TChatNotification = {
  id: string;
  kind: "mention" | "message" | "invite";
  conversation_id: string;
  message_id: string | null;
  actor_id: string | null;
  preview: string;
  read_at: string | null;
  created_at: string;
};

export type TChatEvent = {
  workspace_slug: string;
  conversation_id: string;
} & (
  | { type: "message.created" | "message.updated" | "message.removed"; data: TChatMessage }
  | { type: "notification.created"; data: TChatNotification }
  | { type: "conversation.updated"; data: Record<string, never> }
);
