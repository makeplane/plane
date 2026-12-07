/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import type { EditorRefApi } from "@plane/editor";
import { useTranslation } from "@plane/i18n";
import type { IUserLite } from "@plane/types";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useUser } from "@/hooks/store/user";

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

/** en los pedidos del formulario y de telegram, quien lo pidió figura mencionado en la firma */
const REQUESTER_PATTERN = /Enviado desde [^<]*<mention-component[^>]*entity_identifier="([^"]+)"/;

export type TQuickReplyValues = Partial<Record<"nombre" | "ticket" | "titulo" | "responsable" | "yo", string>>;

/** completa {nombre}, {ticket}, {titulo}, {responsable} y {yo}. lo que no se sabe queda escrito como estaba */
export const fillQuickReply = (text: string, values: TQuickReplyValues) =>
  text.replace(/\{(\w+)\}/g, (found, key: string) => values[key as keyof TQuickReplyValues] || found);

const firstName = (user: IUserLite | undefined) => user?.first_name || user?.display_name || "";

const joinNames = (names: string[]) =>
  names.length > 1 ? `${names.slice(0, -1).join(", ")} y ${names[names.length - 1]}` : (names[0] ?? "");

const fetchQuickReplies = async (url: string): Promise<TQuickReply[]> => {
  const response = await fetch(url);
  if (!response.ok) return [];
  const data = (await response.json()) as { replies?: TQuickReply[] };
  return data.replies ?? [];
};

type Props = {
  editorRef: EditorRefApi | null;
  /** el ticket que se está comentando, para completar las variables */
  issueId?: string;
};

// el botón respuestas rápidas, arriba del cuadro de comentarios. los textos los da tickets-bridge en /respuestas
/** textos ya armados de config.yaml. si tickets-bridge no está o no tiene ninguno, no se muestra */
export const QuickReplies = observer(function QuickReplies(props: Props) {
  const { editorRef, issueId } = props;
  const { t } = useTranslation();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getUserDetails } = useMember();
  const { getProjectIdentifierById } = useProject();
  const { data: currentUser } = useUser();
  const url =
    typeof window === "undefined"
      ? null
      : `${window.location.protocol}//${window.location.hostname}:${BRIDGE_PORT}/respuestas`;
  const { data: replies } = useSWR(url, fetchQuickReplies, {
    revalidateOnFocus: false,
    shouldRetryOnError: false,
  });

  if (!replies?.length || !editorRef) return null;

  // se calcula al elegir, así usa el responsable de ese momento
  const valuesNow = (): TQuickReplyValues => {
    const issue = issueId ? getIssueById(issueId) : undefined;
    if (!issue) return { yo: currentUser?.first_name ?? "" };
    const requesterId = REQUESTER_PATTERN.exec(issue.description_html ?? "")?.[1] ?? issue.created_by;
    const identifier = issue.project_id ? getProjectIdentifierById(issue.project_id) : undefined;
    return {
      nombre: firstName(requesterId ? getUserDetails(requesterId) : undefined),
      ticket: identifier && issue.sequence_id ? `${identifier}-${issue.sequence_id}` : "",
      titulo: issue.name,
      responsable: joinNames((issue.assignee_ids ?? []).map((id) => firstName(getUserDetails(id))).filter(Boolean)),
      yo: currentUser?.first_name ?? "",
    };
  };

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
            onClick={() =>
              editorRef.setEditorValueAtCursorPosition(quickReplyHtml(fillQuickReply(reply.text, valuesNow())))
            }
          />
        ))}
      </MenuContent>
    </Menu>
  );
});
