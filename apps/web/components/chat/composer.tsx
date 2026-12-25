/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useRef, useState } from "react";
import { observer } from "mobx-react";
import { Button } from "@makeplane/propel/components/button";
import { AttachOutline, SendFilled } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import type { EditorRefApi, TMentionSection } from "@plane/editor";
import { useTranslation } from "@plane/i18n";
import type { TChatAttachment, TChatConversation } from "@plane/types";
import { isCommentEmpty } from "@plane/utils";
// components
import { LiteTextEditor } from "@/components/editor/lite-text";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useWorkspace } from "@/hooks/store/use-workspace";
// services
import { ChatService } from "@/services/chat.service";
// store
import { CHAT_FILE_ACCEPT, CHAT_MAX_FILES } from "@/store/chat.helpers";
// local
import { ChatAttachments } from "./attachments";
import { ChatAvatar } from "./avatar";
import { ChatEmojiPicker } from "./emoji-picker";
import { useChatNames } from "./use-chat-names";

const EMPTY = "<p></p>";
const MENTION_LIMIT = 8;
const service = new ChatService();

type Props = {
  workspaceSlug: string;
  conversation: TChatConversation;
  editorId: string;
  initialValue?: string;
  submitLabel: string;
  onSubmit: (html: string, files: TChatAttachment[]) => void;
  /** off while editing: the files of a sent message stay as they are */
  allowFiles?: boolean;
  /** the message already has files, so it may be left without text */
  hasFiles?: boolean;
  onCancel?: () => void;
};

export const ChatComposer = observer(function ChatComposer(props: Props) {
  const { workspaceSlug, conversation, editorId, initialValue, submitLabel, onSubmit, onCancel } = props;
  const { allowFiles = false, hasFiles = false } = props;
  const inputRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<TChatAttachment[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const { t } = useTranslation();
  const { getUserDetails } = useMember();
  const { getWorkspaceBySlug } = useWorkspace();
  const { currentUserId } = useChatNames();
  const editorRef = useRef<EditorRefApi>(null);
  const [isEmpty, setIsEmpty] = useState(isCommentEmpty(initialValue));
  const workspaceId = getWorkspaceBySlug(workspaceSlug)?.id ?? "";

  // the editor keeps the handlers it was created with, so they read the latest values from here
  const latest = useRef({ conversation, currentUserId, onSubmit, files, hasFiles, isUploading });
  latest.current = { conversation, currentUserId, onSubmit, files, hasFiles, isUploading };

  const submit = useCallback(() => {
    const html = editorRef.current?.getDocument().html;
    const { files: attached, hasFiles: kept, isUploading: busy } = latest.current;
    if (busy || !html || (isCommentEmpty(html) && !attached.length && !kept)) return;
    latest.current.onSubmit(html, attached);
    setFiles([]);
    editorRef.current?.clearEditor();
    setIsEmpty(true);
  }, []);

  const upload = async (chosen: File[]) => {
    setIsUploading(true);
    for (const file of chosen.slice(0, CHAT_MAX_FILES - files.length)) {
      try {
        // one at a time keeps the order they were chosen in
        // oxlint-disable-next-line no-await-in-loop
        const saved = await service.upload(workspaceSlug, conversation.id, file);
        setFiles((current) => [...current, saved]);
      } catch (error) {
        console.error("Failed to upload a chat file", error);
        setToast({ type: "error", title: t("chat.file_rejected"), message: file.name });
      }
    }
    setIsUploading(false);
  };

  const searchMembers = useCallback(
    async (query: string): Promise<TMentionSection[]> => {
      const needle = query.trim().toLowerCase();
      const items = latest.current.conversation.member_ids
        .filter((id) => id !== latest.current.currentUserId)
        .map((id) => getUserDetails(id))
        .filter((user) => !!user && user.display_name.toLowerCase().includes(needle))
        .slice(0, MENTION_LIMIT)
        .map((user) => ({
          id: user!.id,
          entity_identifier: user!.id,
          entity_name: "user_mention" as const,
          title: user!.display_name,
          icon: <ChatAvatar userId={user!.id} />,
        }));
      return items.length ? [{ key: "users", items }] : [];
    },
    [getUserDetails]
  );

  return (
    <div className="flex items-end gap-2">
      {allowFiles && (
        <>
          <input
            ref={inputRef}
            type="file"
            multiple
            hidden
            accept={CHAT_FILE_ACCEPT}
            onChange={(e) => {
              void upload(Array.from(e.target.files ?? []));
              e.target.value = "";
            }}
          />
          <button
            type="button"
            aria-label={t("chat.attach")}
            title={t("chat.attach")}
            disabled={isUploading || files.length >= CHAT_MAX_FILES}
            onClick={() => inputRef.current?.click()}
            className="grid size-9 shrink-0 place-items-center rounded-full text-tertiary hover:bg-layer-1 hover:text-accent-primary disabled:opacity-50"
          >
            <AttachOutline className="size-5" />
          </button>
        </>
      )}
      <div className="min-w-0 flex-1 rounded-2xl border border-subtle bg-surface-1 px-3 py-1.5 focus-within:border-accent-strong">
        <ChatAttachments
          workspaceSlug={workspaceSlug}
          conversationId={conversation.id}
          files={files}
          onRemove={(id) => setFiles((current) => current.filter((file) => file.id !== id))}
        />
        {isUploading && <p className="text-caption-sm-regular text-tertiary">{t("chat.uploading")}</p>}
        <LiteTextEditor
          editable
          ref={editorRef}
          id={editorId}
          workspaceId={workspaceId}
          workspaceSlug={workspaceSlug}
          projectId={conversation.project_id ?? undefined}
          variant="none"
          parentClassName="w-full rounded-none border-0 p-0"
          containerClassName="min-h-min max-h-[200px] overflow-y-auto overscroll-contain"
          displayConfig={{ fontSize: "small-font" }}
          initialValue={initialValue ?? EMPTY}
          placeholder={t("chat.placeholder")}
          disabledExtensions={["image", "slash-commands"]}
          mentionSearch={searchMembers}
          referenceContext="chat"
          onChange={(_json, html) => setIsEmpty(isCommentEmpty(html))}
          onEnterKeyPress={submit}
          // images are switched off above, so nothing is ever uploaded
          uploadFile={async () => {
            throw new Error("Files cannot be sent in chat");
          }}
          duplicateFile={async () => {
            throw new Error("Files cannot be sent in chat");
          }}
        />
      </div>
      <ChatEmojiPicker
        onEmoji={(emoji) => editorRef.current?.setEditorValueAtCursorPosition(emoji)}
        // a message being edited stays a message; a sticker is one of its own
        onSticker={onCancel ? undefined : (emoji) => onSubmit(`<p>${emoji}</p>`, [])}
      />
      {onCancel && <Button variant="ghost" size="sm" stretch="auto" label={t("chat.cancel")} onClick={onCancel} />}
      <button
        type="button"
        aria-label={submitLabel}
        title={submitLabel}
        disabled={isUploading || (isEmpty && !files.length && !hasFiles)}
        onClick={submit}
        className="grid size-9 shrink-0 place-items-center rounded-full bg-accent-primary text-on-color transition-opacity disabled:opacity-40"
      >
        <SendFilled className="size-4 rtl:-scale-x-100" />
      </button>
    </div>
  );
});
