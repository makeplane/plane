/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TChatAttachment } from "@plane/types";
// services
import { ChatService } from "@/services/chat.service";
// store
import { formatFileSize } from "@/store/chat.helpers";

const service = new ChatService();

type Props = {
  workspaceSlug: string;
  conversationId: string;
  files: TChatAttachment[];
  /** set while writing: each file can be taken off again */
  onRemove?: (id: string) => void;
};

export function ChatAttachments({ workspaceSlug, conversationId, files, onRemove }: Props) {
  const { t } = useTranslation();
  if (!files.length) return null;

  return (
    <ul className="flex flex-wrap gap-2 py-1">
      {files.map((file) => {
        const url = service.fileUrl(workspaceSlug, conversationId, file.id);
        return (
          <li key={file.id} className="flex max-w-full items-center gap-2 rounded-md border border-subtle px-2 py-1">
            {file.content_type.startsWith("image/") && !onRemove && (
              <img src={url} alt={file.name} className="max-h-40 max-w-60 rounded-sm object-contain" />
            )}
            {/* the server sends every file as a download, never as a page */}
            <a
              href={url}
              download
              rel="noopener noreferrer"
              className="min-w-0 truncate text-body-xs-medium"
              dir="auto"
            >
              {file.name}
            </a>
            <span className="shrink-0 text-caption-sm-regular text-tertiary">{formatFileSize(file.size)}</span>
            {onRemove && (
              <button
                type="button"
                onClick={() => onRemove(file.id)}
                aria-label={`${t("chat.remove_file")}: ${file.name}`}
                className="shrink-0 text-body-xs-medium text-tertiary hover:text-primary"
              >
                ×
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
