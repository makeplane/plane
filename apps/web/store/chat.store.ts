/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { action, computed, makeObservable, observable, runInAction } from "mobx";
import { computedFn } from "mobx-utils";
import { v4 as uuidv4 } from "uuid";
import type {
  TChatAttachment,
  TChatConversation,
  TChatEvent,
  TChatMessage,
  TChatMessageCursor,
  TChatNotification,
} from "@plane/types";
import { ChatService } from "@/services/chat.service";
import type { CoreRootStore } from "./root.store";
import { mergeMessages } from "./chat.helpers";

type TPageInfo = { hasMoreBefore: boolean; hasMoreAfter: boolean };

export interface IChatStore {
  conversations: TChatConversation[];
  notifications: TChatNotification[];
  messages: Record<string, TChatMessage[]>;
  pages: Record<string, TPageInfo>;
  isLoaded: boolean;
  activeId: string | undefined;
  totalUnread: number;
  unreadNotifications: number;
  workspaceConversation: TChatConversation | undefined;
  getConversation: (id: string) => TChatConversation | undefined;
  projectConversation: (projectId: string) => TChatConversation | undefined;
  unreadOf: (id: string | undefined) => number;
  setActive: (id: string | undefined) => void;
  fetchConversations: (slug: string) => Promise<void>;
  fetchNotifications: (slug: string) => Promise<void>;
  fetchMessages: (slug: string, id: string, cursor?: TChatMessageCursor) => Promise<void>;
  catchUp: (slug: string) => Promise<void>;
  send: (slug: string, id: string, bodyHtml: string, attachments?: TChatAttachment[]) => Promise<void>;
  retry: (slug: string, message: TChatMessage) => Promise<void>;
  edit: (slug: string, message: TChatMessage, bodyHtml: string) => Promise<void>;
  remove: (slug: string, message: TChatMessage) => Promise<void>;
  markRead: (slug: string, id: string) => Promise<void>;
  setMuted: (slug: string, id: string, muted: boolean) => Promise<void>;
  createPrivate: (slug: string, memberIds: string[], name?: string) => Promise<TChatConversation>;
  invite: (slug: string, id: string, memberIds: string[]) => Promise<void>;
  removeMember: (slug: string, id: string, userId: string) => Promise<void>;
  rename: (slug: string, id: string, name: string) => Promise<void>;
  markNotificationsRead: (slug: string, ids?: string[]) => Promise<void>;
  applyEvent: (slug: string, event: TChatEvent) => void;
}

export class ChatStore implements IChatStore {
  conversations: TChatConversation[] = [];
  notifications: TChatNotification[] = [];
  messages: Record<string, TChatMessage[]> = {};
  pages: Record<string, TPageInfo> = {};
  isLoaded = false;
  activeId: string | undefined = undefined;
  private slug: string | undefined = undefined;
  private service = new ChatService();

  constructor(private rootStore: CoreRootStore) {
    makeObservable(this, {
      conversations: observable,
      notifications: observable,
      messages: observable,
      pages: observable,
      isLoaded: observable,
      activeId: observable,
      totalUnread: computed,
      unreadNotifications: computed,
      workspaceConversation: computed,
      setActive: action,
      applyEvent: action,
    });
  }

  get totalUnread() {
    return this.conversations.reduce((total, row) => total + row.unread_count, 0);
  }

  get unreadNotifications() {
    return this.notifications.filter((row) => !row.read_at).length;
  }

  get workspaceConversation() {
    return this.conversations.find((row) => row.kind === "workspace");
  }

  getConversation = computedFn((id: string) => this.conversations.find((row) => row.id === id));

  projectConversation = computedFn((projectId: string) =>
    this.conversations.find((row) => row.project_id === projectId)
  );

  unreadOf = (id: string | undefined) => (id ? (this.getConversation(id)?.unread_count ?? 0) : 0);

  setActive = (id: string | undefined) => {
    this.activeId = id;
  };

  /** Drops everything when the workspace changes. */
  private enter(slug: string) {
    if (this.slug === slug) return;
    this.slug = slug;
    this.conversations = [];
    this.notifications = [];
    this.messages = {};
    this.pages = {};
    this.isLoaded = false;
  }

  fetchConversations = async (slug: string) => {
    runInAction(() => this.enter(slug));
    const rows = await this.service.conversations(slug);
    runInAction(() => {
      if (this.slug !== slug) return;
      this.conversations = rows;
      this.isLoaded = true;
      const known = new Set(rows.map((row) => row.id));
      for (const id of Object.keys(this.messages)) if (!known.has(id)) delete this.messages[id];
    });
  };

  fetchNotifications = async (slug: string) => {
    runInAction(() => this.enter(slug));
    const rows = await this.service.notifications(slug);
    runInAction(() => {
      if (this.slug === slug) this.notifications = rows;
    });
  };

  fetchMessages = async (slug: string, id: string, cursor?: TChatMessageCursor) => {
    const page = await this.service.messages(slug, id, cursor);
    runInAction(() => {
      if (this.slug !== slug) return;
      const extends_ = cursor && !("around" in cursor);
      // what is still being sent survives a reload of the latest page
      const pending = (this.messages[id] ?? []).filter((row) => row.status);
      // a latest page that reaches what is on screen only adds to it: the reader keeps their place
      const shown = new Set((this.messages[id] ?? []).filter((row) => !row.status).map((row) => row.id));
      const reaches = !cursor && page.results.some((row) => shown.has(row.id));
      this.messages[id] = mergeMessages(extends_ || reaches ? (this.messages[id] ?? []) : pending, page.results);
      const before = this.pages[id];
      const olderKept = reaches || (cursor && "after" in cursor);
      this.pages[id] = {
        hasMoreBefore: olderKept ? (before?.hasMoreBefore ?? false) : page.has_more_before,
        hasMoreAfter: cursor && "before" in cursor ? (before?.hasMoreAfter ?? false) : page.has_more_after,
      };
    });
  };

  /** After a lost connection: the lists, and what was written in the open chat meanwhile. */
  catchUp = async (slug: string) => {
    await Promise.all([this.fetchConversations(slug), this.fetchNotifications(slug)]);
    const id = this.activeId;
    if (!id || !this.getConversation(id) || !this.messages[id]) return;
    // the latest page also brings edits and removals made while away
    if (!this.pages[id]?.hasMoreAfter) await this.fetchMessages(slug, id);
  };

  private put(message: TChatMessage) {
    const id = message.conversation_id;
    if (!this.messages[id]) return;
    this.messages[id] = mergeMessages(this.messages[id], [message]);
  }

  private deliver = async (slug: string, message: TChatMessage) => {
    runInAction(() => this.put({ ...message, status: "sending" }));
    try {
      const saved = await this.service.send(
        slug,
        message.conversation_id,
        message.body_html,
        message.client_id,
        message.attachments?.map((file) => file.id)
      );
      runInAction(() => this.put(saved));
    } catch (error) {
      console.error("Failed to send a chat message", error);
      runInAction(() => this.put({ ...message, status: "failed" }));
    }
  };

  send = async (slug: string, id: string, bodyHtml: string, attachments: TChatAttachment[] = []) => {
    // writing from an old page: come back to the latest messages first
    if (this.pages[id]?.hasMoreAfter) await this.fetchMessages(slug, id);
    runInAction(() => {
      this.messages[id] ??= [];
    });
    const clientId = uuidv4();
    await this.deliver(slug, {
      id: clientId,
      client_id: clientId,
      conversation_id: id,
      sender_id: this.rootStore.user.data?.id ?? "",
      body_html: bodyHtml,
      attachments,
      created_at: new Date().toISOString(),
      edited_at: null,
      is_removed: false,
    });
  };

  retry = (slug: string, message: TChatMessage) => this.deliver(slug, message);

  edit = async (slug: string, message: TChatMessage, bodyHtml: string) => {
    const saved = await this.service.edit(slug, message.conversation_id, message.id, bodyHtml);
    runInAction(() => this.put(saved));
  };

  remove = async (slug: string, message: TChatMessage) => {
    await this.service.remove(slug, message.conversation_id, message.id);
    runInAction(() => this.put({ ...message, body_html: "", attachments: [], is_removed: true }));
  };

  private patch(id: string, changes: Partial<TChatConversation>) {
    this.conversations = this.conversations.map((row) => (row.id === id ? { ...row, ...changes } : row));
  }

  markRead = async (slug: string, id: string) => {
    runInAction(() => {
      this.patch(id, { unread_count: 0 });
      this.notifications = this.notifications.map((row) =>
        row.conversation_id === id && !row.read_at ? { ...row, read_at: new Date().toISOString() } : row
      );
    });
    await this.service.markRead(slug, id);
  };

  setMuted = async (slug: string, id: string, muted: boolean) => {
    await this.service.setMuted(slug, id, muted);
    runInAction(() => this.patch(id, { muted }));
  };

  createPrivate = async (slug: string, memberIds: string[], name?: string) => {
    const conversation = await this.service.createPrivate(slug, memberIds, name);
    await this.fetchConversations(slug);
    return conversation;
  };

  invite = async (slug: string, id: string, memberIds: string[]) => {
    await this.service.invite(slug, id, memberIds);
    await this.fetchConversations(slug);
  };

  removeMember = async (slug: string, id: string, userId: string) => {
    await this.service.removeMember(slug, id, userId);
    await this.fetchConversations(slug);
  };

  rename = async (slug: string, id: string, name: string) => {
    await this.service.rename(slug, id, name);
    await this.fetchConversations(slug);
  };

  markNotificationsRead = async (slug: string, ids?: string[]) => {
    runInAction(() => {
      this.notifications = this.notifications.map((row) =>
        !row.read_at && (!ids || ids.includes(row.id)) ? { ...row, read_at: new Date().toISOString() } : row
      );
    });
    await this.service.markNotificationsRead(slug, ids);
  };

  applyEvent = (slug: string, event: TChatEvent) => {
    if (event.workspace_slug !== slug || this.slug !== slug) return;
    const reload = () => void this.fetchConversations(slug).catch((error) => console.error(error));

    if (event.type === "notification.created") {
      this.notifications = [event.data, ...this.notifications.filter((row) => row.id !== event.data.id)];
      return;
    }
    if (event.type === "conversation.updated") {
      reload();
      return;
    }

    const message = event.data;
    const conversation = this.getConversation(message.conversation_id);
    // an old page is on screen: the new message is read when the person returns to the latest
    // an edit or removal of a message that is not loaded would leave a hole in the history around it
    const isShown = this.messages[message.conversation_id]?.some((row) => row.id === message.id);
    if (event.type === "message.created" ? !this.pages[message.conversation_id]?.hasMoreAfter : isShown)
      this.put(message);
    if (!conversation) return reload();
    if (event.type === "message.removed") return reload();
    if (event.type !== "message.created") return;
    const mine = message.sender_id === this.rootStore.user.data?.id;
    this.patch(conversation.id, {
      last_message_at: message.created_at,
      unread_count: conversation.unread_count + (mine ? 0 : 1),
    });
  };
}
