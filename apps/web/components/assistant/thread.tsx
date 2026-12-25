/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef } from "react";
import { useTranslation } from "@plane/i18n";
import type { TAIConversation } from "@plane/types";
// local imports
import { ActionCard } from "./action-card";
import { AssistantAnswer } from "./answer";
import { errorKey } from "./shared";

type TProps = {
  workspaceSlug: string;
  projectKeys: string[];
  conversation: TAIConversation;
  deciding: boolean;
  onDecide: (actionId: string, decision: "approve" | "reject") => void;
};

export function AssistantThread({ workspaceSlug, projectKeys, conversation, deciding, onDecide }: TProps) {
  const { t, currentLocale } = useTranslation();
  const end = useRef<HTMLDivElement>(null);
  const running = conversation.state === "running";
  const last = conversation.messages.at(-1);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [conversation.messages.length, conversation.state]);

  return (
    <div className="flex flex-col gap-3" aria-live="polite">
      {conversation.messages.map((message) =>
        message.role === "user" ? (
          <div
            key={message.id}
            dir="auto"
            className="max-w-[85%] self-end rounded-lg bg-surface-2 px-3 py-2 text-body-sm-regular break-words whitespace-pre-wrap text-primary"
          >
            {message.content}
          </div>
        ) : (
          <div key={message.id} className="flex flex-col gap-2">
            {message.tools.length > 0 && (
              <span className="text-caption-sm-regular text-tertiary">
                {message.tools.map((tool) => t(`assistant.tools.${tool}`)).join(" · ")}
              </span>
            )}
            {message.content && (
              <AssistantAnswer text={message.content} workspaceSlug={workspaceSlug} projectKeys={projectKeys} />
            )}
            {conversation.actions
              .filter((action) => action.message_id === message.id)
              .map((action) => (
                <ActionCard
                  key={action.id}
                  action={action}
                  canDecide={!running && !deciding}
                  onDecide={(decision) => onDecide(action.id, decision)}
                />
              ))}
          </div>
        )
      )}
      {running && (
        <span className="animate-pulse text-body-xs-regular text-tertiary">
          {last?.tools.length
            ? `${t(`assistant.tools.${last.tools[last.tools.length - 1]}`)}…`
            : t("assistant.thinking")}
        </span>
      )}
      {conversation.state === "failed" && (
        <p className="text-body-xs-medium text-danger-primary">
          {t(errorKey(conversation.error))}
          {conversation.retry_at &&
            ` ${t("assistant.retry_at", {
              time: new Intl.DateTimeFormat(currentLocale, { dateStyle: "short", timeStyle: "short" }).format(
                new Date(conversation.retry_at)
              ),
            })}`}
        </p>
      )}
      <div ref={end} />
    </div>
  );
}
