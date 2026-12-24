/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useRouter } from "next/navigation";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import type { TChatConversation } from "@plane/types";
// hooks
import { useChat } from "@/hooks/store/use-chat";
// local
import { ChatAvatar } from "./avatar";
import { ChatMemberPicker } from "./member-picker";
import { useChatNames } from "./use-chat-names";

type Props = {
  workspaceSlug: string;
  conversation: TChatConversation;
  isOpen: boolean;
  onClose: () => void;
};

export const ChatMembersModal = observer(function ChatMembersModal(props: Props) {
  const { workspaceSlug, conversation, isOpen, onClose } = props;
  const { t } = useTranslation();
  const router = useRouter();
  const chat = useChat();
  const { personName, currentUserId } = useChatNames();
  const [selected, setSelected] = useState<string[]>([]);
  const [name, setName] = useState<string>();

  const isPrivate = conversation.kind === "private";
  const isGroup = isPrivate && !conversation.is_direct;
  const isOwner = conversation.owner_id === currentUserId;

  const run = async (action: () => Promise<void>) => {
    try {
      await action();
    } catch (error) {
      console.error("Chat action failed", error);
      setToast({ type: "error", title: t("chat.error"), message: "" });
    }
  };

  const leave = () =>
    run(async () => {
      await chat.removeMember(workspaceSlug, conversation.id, currentUserId ?? "");
      onClose();
      router.push(`/${workspaceSlug}/chat`);
    });

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="md">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t("chat.members")}</DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-4">
              {isGroup && (
                <div className="flex gap-2">
                  <input
                    value={name ?? conversation.name}
                    maxLength={80}
                    onChange={(e) => setName(e.target.value)}
                    placeholder={t("chat.name")}
                    aria-label={t("chat.name")}
                    className="min-w-0 flex-1 rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-xs-regular outline-none"
                  />
                  <Button
                    variant="secondary"
                    size="sm"
                    stretch="auto"
                    label={t("chat.rename")}
                    disabled={name === undefined || name === conversation.name}
                    onClick={() => void run(() => chat.rename(workspaceSlug, conversation.id, (name ?? "").trim()))}
                  />
                </div>
              )}

              <ul className="max-h-56 overflow-y-auto">
                {conversation.member_ids.map((id) => (
                  <li key={id} className="flex items-center gap-2 py-1 text-body-xs-regular text-primary">
                    <ChatAvatar userId={id} />
                    <span className="truncate">{personName(id)}</span>
                    {isGroup && isOwner && id !== currentUserId && (
                      <span className="ms-auto">
                        <Button
                          variant="ghost"
                          size="sm"
                          stretch="auto"
                          label={t("chat.remove")}
                          onClick={() => void run(() => chat.removeMember(workspaceSlug, conversation.id, id))}
                        />
                      </span>
                    )}
                  </li>
                ))}
              </ul>

              {isPrivate && (
                <div className="flex flex-col gap-2">
                  <p className="text-caption-sm-regular text-tertiary">{t("chat.history_warning")}</p>
                  <ChatMemberPicker
                    workspaceSlug={workspaceSlug}
                    excluded={conversation.member_ids}
                    selected={selected}
                    onChange={setSelected}
                  />
                  <div className="flex justify-between gap-2">
                    <Button
                      variant="primary"
                      size="sm"
                      stretch="auto"
                      label={t("chat.invite")}
                      disabled={!selected.length}
                      onClick={() =>
                        void run(async () => {
                          await chat.invite(workspaceSlug, conversation.id, selected);
                          setSelected([]);
                        })
                      }
                    />
                    {isGroup && (
                      <Button
                        variant="ghost"
                        size="sm"
                        stretch="auto"
                        label={t("chat.leave")}
                        onClick={() => void leave()}
                      />
                    )}
                  </div>
                </div>
              )}
            </div>
          </DialogBody>
        </DialogMain>
      </DialogContent>
    </Dialog>
  );
});
