/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useRef, useState } from "react";
import { observer } from "mobx-react";
import { Button } from "@makeplane/propel/components/button";
import type { EditorRefApi, TMentionSection } from "@plane/editor";
import { useTranslation } from "@plane/i18n";
import type { TChatConversation } from "@plane/types";
import { isCommentEmpty } from "@plane/utils";
// components
import { LiteTextEditor } from "@/components/editor/lite-text";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useWorkspace } from "@/hooks/store/use-workspace";
// local
import { ChatAvatar } from "./avatar";
import { useChatNames } from "./use-chat-names";

const EMPTY = "<p></p>";
const MENTION_LIMIT = 8;

type Props = {
  workspaceSlug: string;
  conversation: TChatConversation;
  editorId: string;
  initialValue?: string;
  submitLabel: string;
  onSubmit: (html: string) => void;
  onCancel?: () => void;
};

export const ChatComposer = observer(function ChatComposer(props: Props) {
  const { workspaceSlug, conversation, editorId, initialValue, submitLabel, onSubmit, onCancel } = props;
  const { t } = useTranslation();
  const { getUserDetails } = useMember();
  const { getWorkspaceBySlug } = useWorkspace();
  const { currentUserId } = useChatNames();
  const editorRef = useRef<EditorRefApi>(null);
  const [isEmpty, setIsEmpty] = useState(isCommentEmpty(initialValue));
  const workspaceId = getWorkspaceBySlug(workspaceSlug)?.id ?? "";

  // the editor keeps the handlers it was created with, so they read the latest values from here
  const latest = useRef({ conversation, currentUserId, onSubmit });
  latest.current = { conversation, currentUserId, onSubmit };

  const submit = useCallback(() => {
    const html = editorRef.current?.getDocument().html;
    if (!html || isCommentEmpty(html)) return;
    latest.current.onSubmit(html);
    editorRef.current?.clearEditor();
    setIsEmpty(true);
  }, []);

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
      <div className="min-w-0 flex-1 rounded-md border border-subtle bg-surface-1 px-2 py-1">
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
      {onCancel && <Button variant="ghost" size="sm" stretch="auto" label={t("chat.cancel")} onClick={onCancel} />}
      <Button variant="primary" size="sm" stretch="auto" label={submitLabel} disabled={isEmpty} onClick={submit} />
    </div>
  );
});
