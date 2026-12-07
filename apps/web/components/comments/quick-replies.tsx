/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import type { EditorRefApi } from "@plane/editor";
import { useTranslation } from "@plane/i18n";

// tickets-bridge corre en la misma máquina que plane, en este puerto
const BRIDGE_PORT = 8090;

type TQuickReply = {
  title: string;
  text: string;
};

const escapeHtml = (text: string) =>
  text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** el texto como párrafos, uno por renglón, para el editor */
export const quickReplyHtml = (text: string) =>
  text
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => `<p>${escapeHtml(line)}</p>`)
    .join("");

const fetchQuickReplies = async (url: string): Promise<TQuickReply[]> => {
  const response = await fetch(url);
  if (!response.ok) return [];
  const data = (await response.json()) as { replies?: TQuickReply[] };
  return data.replies ?? [];
};

type Props = {
  editorRef: EditorRefApi | null;
};

/** textos ya armados de config.yaml. si tickets-bridge no está o no tiene ninguno, no se muestra */
export function QuickReplies(props: Props) {
  const { editorRef } = props;
  const { t } = useTranslation();
  const url =
    typeof window === "undefined"
      ? null
      : `${window.location.protocol}//${window.location.hostname}:${BRIDGE_PORT}/respuestas`;
  const { data: replies } = useSWR(url, fetchQuickReplies, {
    revalidateOnFocus: false,
    shouldRetryOnError: false,
  });

  if (!replies?.length || !editorRef) return null;

  return (
    <Menu>
      <MenuTrigger
        render={
          <Button type="button" variant="ghost" size="sm" stretch="auto" label={t("issue.comments.quick_replies")} />
        }
      />
      <MenuContent side="top" align="end">
        {replies.map((reply) => (
          <MenuItem
            key={reply.title}
            label={reply.title}
            description={reply.text.length > 80 ? `${reply.text.slice(0, 80)}…` : reply.text}
            onClick={() => editorRef.setEditorValueAtCursorPosition(quickReplyHtml(reply.text))}
          />
        ))}
      </MenuContent>
    </Menu>
  );
}
