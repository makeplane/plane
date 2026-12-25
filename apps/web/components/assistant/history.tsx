/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { useTranslation } from "@plane/i18n";
import type { TAIConversationSummary } from "@plane/types";

type TProps = {
  conversations: TAIConversationSummary[];
  onOpen: (id: string) => void;
  onDelete: (id: string) => Promise<void>;
};

export function AssistantHistory({ conversations, onOpen, onDelete }: TProps) {
  const { t } = useTranslation();
  const [deleting, setDeleting] = useState<string | null>(null);

  if (conversations.length === 0)
    return <p className="p-4 text-body-xs-regular text-tertiary">{t("assistant.no_history")}</p>;

  return (
    <div className="flex flex-col divide-y divide-subtle overflow-y-auto px-3">
      {conversations.map((conversation) => (
        <div key={conversation.id} className="flex items-center justify-between gap-2 py-2">
          <button
            type="button"
            dir="auto"
            className="min-w-0 flex-1 truncate text-start text-body-sm-regular text-primary"
            onClick={() => onOpen(conversation.id)}
          >
            {conversation.title}
          </button>
          <Button
            variant="danger-outline"
            stretch="auto"
            size="sm"
            label={t(deleting === conversation.id ? "assistant.delete_confirm" : "assistant.delete")}
            onClick={async () => {
              if (deleting !== conversation.id) return setDeleting(conversation.id);
              await onDelete(conversation.id);
              setDeleting(null);
            }}
          />
        </div>
      ))}
    </div>
  );
}
