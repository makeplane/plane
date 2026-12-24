/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type {
  TChatAttachment,
  TChatConversation,
  TChatMessage,
  TChatMessageCursor,
  TChatMessagePage,
  TChatNotification,
} from "@plane/types";
import { APIService } from "@/services/api.service";

export class ChatService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private root = (slug: string) => `/api/workspaces/${slug}/chat`;
  private conversation = (slug: string, id: string) => `${this.root(slug)}/conversations/${id}`;

  private async data<T>(request: Promise<{ data: T }>): Promise<T> {
    try {
      return (await request).data;
    } catch (error) {
      throw (error as { response?: { data?: unknown } })?.response?.data ?? error;
    }
  }

  conversations(slug: string) {
    return this.data<TChatConversation[]>(this.get(`${this.root(slug)}/conversations/`));
  }

  createPrivate(slug: string, member_ids: string[], name?: string) {
    return this.data<TChatConversation>(this.post(`${this.root(slug)}/conversations/`, { member_ids, name }));
  }

  rename(slug: string, id: string, name: string) {
    return this.data<TChatConversation>(this.patch(`${this.conversation(slug, id)}/`, { name }));
  }

  invite(slug: string, id: string, member_ids: string[]) {
    return this.data<TChatConversation>(this.post(`${this.conversation(slug, id)}/members/`, { member_ids }));
  }

  removeMember(slug: string, id: string, userId: string) {
    return this.data<void>(this.delete(`${this.conversation(slug, id)}/members/${userId}/`));
  }

  messages(slug: string, id: string, cursor?: TChatMessageCursor) {
    return this.data<TChatMessagePage>(this.get(`${this.conversation(slug, id)}/messages/`, { params: cursor }));
  }

  send(slug: string, id: string, body_html: string, client_id: string, attachment_ids: string[] = []) {
    return this.data<TChatMessage>(
      this.post(`${this.conversation(slug, id)}/messages/`, { body_html, client_id, attachment_ids })
    );
  }

  edit(slug: string, id: string, messageId: string, body_html: string) {
    return this.data<TChatMessage>(this.patch(`${this.conversation(slug, id)}/messages/${messageId}/`, { body_html }));
  }

  remove(slug: string, id: string, messageId: string) {
    return this.data<void>(this.delete(`${this.conversation(slug, id)}/messages/${messageId}/`));
  }

  upload(slug: string, id: string, file: File) {
    const data = new FormData();
    data.append("file", file);
    return this.data<TChatAttachment>(
      this.post(`${this.conversation(slug, id)}/files/`, data, { headers: { "Content-Type": "multipart/form-data" } })
    );
  }

  fileUrl(slug: string, id: string, fileId: string) {
    return `${this.baseURL}${this.conversation(slug, id)}/files/${fileId}/`;
  }

  markRead(slug: string, id: string) {
    return this.data<void>(this.post(`${this.conversation(slug, id)}/read/`));
  }

  setMuted(slug: string, id: string, muted: boolean) {
    return this.data<void>(this.post(`${this.conversation(slug, id)}/state/`, { muted }));
  }

  notifications(slug: string) {
    return this.data<TChatNotification[]>(this.get(`${this.root(slug)}/notifications/`));
  }

  markNotificationsRead(slug: string, ids?: string[]) {
    return this.data<void>(this.post(`${this.root(slug)}/notifications/read/`, { ids }));
  }
}
