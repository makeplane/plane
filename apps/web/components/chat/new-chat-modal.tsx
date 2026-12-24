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
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
// hooks
import { useChat } from "@/hooks/store/use-chat";
import { useUser } from "@/hooks/store/user";
// local
import { ChatMemberPicker } from "./member-picker";

type Props = { workspaceSlug: string; isOpen: boolean; onClose: () => void };

export const NewChatModal = observer(function NewChatModal({ workspaceSlug, isOpen, onClose }: Props) {
  const { t } = useTranslation();
  const router = useRouter();
  const chat = useChat();
  const { data: currentUser } = useUser();
  const [selected, setSelected] = useState<string[]>([]);
  const [name, setName] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  const close = () => {
    setSelected([]);
    setName("");
    onClose();
  };

  const start = async () => {
    setIsSaving(true);
    try {
      const conversation = await chat.createPrivate(
        workspaceSlug,
        selected,
        selected.length > 1 ? name.trim() : undefined
      );
      close();
      router.push(`/${workspaceSlug}/chat/${conversation.id}`);
    } catch (error) {
      console.error("Failed to start a chat", error);
      setToast({ type: "error", title: t("chat.error"), message: "" });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && close()}>
      <DialogContent size="md">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t("chat.new_chat")}</DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-3">
              <ChatMemberPicker
                workspaceSlug={workspaceSlug}
                excluded={currentUser ? [currentUser.id] : []}
                selected={selected}
                onChange={setSelected}
              />
              {selected.length > 1 && (
                <input
                  value={name}
                  maxLength={80}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={t("chat.name")}
                  aria-label={t("chat.name")}
                  className="w-full rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-xs-regular outline-none"
                />
              )}
            </div>
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button variant="ghost" size="sm" stretch="auto" label={t("chat.cancel")} onClick={close} />
          <Button
            variant="primary"
            size="sm"
            stretch="auto"
            label={t("chat.start")}
            disabled={!selected.length || isSaving}
            onClick={() => void start()}
          />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
});
