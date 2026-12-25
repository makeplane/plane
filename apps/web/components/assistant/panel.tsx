/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { useParams } from "next/navigation";
import { Button } from "@makeplane/propel/components/button";
import { AddOutline, CloseOutline, HelpOutline, HistoryOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TAIAssistantStatus, TAIConversation, TAIScreenContext } from "@plane/types";
import { AIModelPicker } from "@/components/ai/model-picker";
import { useChosenModel } from "@/components/ai/use-chosen-model";
// local imports
import { AssistantGuide } from "./guide";
import { AssistantHistory } from "./history";
import { aiAssistantService, errorKey, refusalCode } from "./shared";
import { AssistantThread } from "./thread";

const POLL_MS = 700;
const SUGGESTIONS = ["mine", "create", "timer"] as const;

type TProps = {
  workspaceSlug: string;
  status: TAIAssistantStatus;
  conversationId: string | null;
  setConversationId: (id: string | null) => void;
  onStatusChange: () => Promise<unknown>;
  onClose: () => void;
};

type THeaderButtonProps = { label: string; Icon: typeof AddOutline; onClick: () => void };

function HeaderButton({ label, Icon, onClick }: THeaderButtonProps) {
  return (
    <button
      type="button"
      className="grid size-7 place-items-center rounded-md text-secondary hover:bg-surface-2"
      aria-label={label}
      title={label}
      onClick={onClick}
    >
      <Icon className="size-4" />
    </button>
  );
}

export function AssistantPanel(props: TProps) {
  const { workspaceSlug, status, conversationId, setConversationId, onStatusChange, onClose } = props;
  const { t } = useTranslation();
  const params = useParams();
  const [view, setView] = useState<"chat" | "history" | "guide">("chat");
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const { models, model, setModel } = useChosenModel(workspaceSlug, status.models ?? []);

  const { data: conversation, mutate } = useSWR<TAIConversation>(
    conversationId ? ["AI_CONVERSATION", workspaceSlug, conversationId] : null,
    () => aiAssistantService.conversation(workspaceSlug, conversationId ?? ""),
    { refreshInterval: (data) => (data?.state === "running" ? POLL_MS : 0) }
  );

  const running = conversation?.state === "running";

  const screen = (): TAIScreenContext => ({
    project_id: params.projectId?.toString(),
    work_item: params.workItem?.toString(),
  });

  const send = async (message: string) => {
    if (!message.trim() || sending || running) return;
    setSending(true);
    setRefusal(null);
    try {
      const next = conversationId
        ? await aiAssistantService.send(workspaceSlug, conversationId, message, screen(), model)
        : await aiAssistantService.start(workspaceSlug, message, screen(), model);
      setText("");
      if (conversationId) await mutate(next, { revalidate: false });
      else setConversationId(next.id);
      await onStatusChange();
    } catch (error) {
      setRefusal(refusalCode(error));
    } finally {
      setSending(false);
    }
  };

  const decide = async (actionId: string, decision: "approve" | "reject") => {
    setDeciding(true);
    setRefusal(null);
    try {
      await mutate(await aiAssistantService.decide(workspaceSlug, actionId, decision), { revalidate: false });
    } catch (error) {
      setRefusal(refusalCode(error));
      await mutate();
    } finally {
      setDeciding(false);
    }
  };

  const open = (id: string | null) => {
    setConversationId(id);
    setRefusal(null);
    setView("chat");
  };

  return (
    <div
      role="dialog"
      aria-label={t("assistant.title")}
      className="shadow-lg flex h-[600px] max-h-[calc(100vh-6rem)] w-[400px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-lg border border-strong bg-surface-1"
    >
      <div className="flex items-center justify-between gap-2 border-b border-subtle px-3 py-2">
        <span className="text-body-sm-semibold text-primary">{t("assistant.title")}</span>
        <div className="flex items-center gap-1">
          <HeaderButton label={t("assistant.new_chat")} Icon={AddOutline} onClick={() => open(null)} />
          <HeaderButton
            label={t("assistant.history")}
            Icon={HistoryOutline}
            onClick={() => setView(view === "history" ? "chat" : "history")}
          />
          <HeaderButton
            label={t("assistant.help")}
            Icon={HelpOutline}
            onClick={() => setView(view === "guide" ? "chat" : "guide")}
          />
          <HeaderButton label={t("assistant.close")} Icon={CloseOutline} onClick={onClose} />
        </div>
      </div>

      {view === "guide" && <AssistantGuide />}
      {view === "history" && (
        <AssistantHistory
          conversations={status.conversations}
          onOpen={open}
          onDelete={async (id) => {
            await aiAssistantService.remove(workspaceSlug, id);
            if (id === conversationId) setConversationId(null);
            await onStatusChange();
          }}
        />
      )}
      {view === "chat" && (
        <>
          <div className="flex-1 overflow-y-auto p-3">
            {conversation && conversationId ? (
              <AssistantThread
                workspaceSlug={workspaceSlug}
                projectKeys={status.project_keys ?? []}
                conversation={conversation}
                deciding={deciding}
                onDecide={decide}
              />
            ) : (
              <div className="flex flex-col gap-2">
                <p className="text-body-sm-regular text-secondary">
                  {t(status.configured ? "assistant.welcome" : "assistant.errors.not_configured")}
                </p>
                {status.configured &&
                  SUGGESTIONS.map((suggestion) => (
                    <Button
                      key={suggestion}
                      variant="secondary"
                      stretch="auto"
                      size="sm"
                      label={t(`assistant.suggestions.${suggestion}`)}
                      disabled={sending}
                      onClick={() => send(t(`assistant.suggestions.${suggestion}`))}
                    />
                  ))}
              </div>
            )}
          </div>
          {refusal && <p className="px-3 text-body-xs-medium text-danger-primary">{t(errorKey(refusal))}</p>}
          {models.length > 1 && (
            <div className="border-t border-subtle px-3 pt-2">
              <AIModelPicker models={models} value={model} onChange={setModel} />
            </div>
          )}
          <form
            className={
              models.length > 1 ? "flex items-end gap-2 p-3" : "flex items-end gap-2 border-t border-subtle p-3"
            }
            onSubmit={(event) => {
              event.preventDefault();
              void send(text);
            }}
          >
            <textarea
              dir="auto"
              rows={2}
              maxLength={4000}
              value={text}
              placeholder={t("assistant.placeholder")}
              aria-label={t("assistant.placeholder")}
              disabled={!status.configured}
              className="min-w-0 flex-1 resize-none rounded-md border border-subtle bg-surface-1 px-2 py-1.5 text-body-sm-regular text-primary outline-none focus:border-accent-strong"
              onChange={(event) => setText(event.target.value)}
              onKeyDown={(event) => {
                // Enter sends; Shift+Enter is a new line; an input method may be composing
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  void send(text);
                }
                // the application's keyboard shortcuts must not act on what is typed here
                event.stopPropagation();
              }}
            />
            <Button
              type="submit"
              variant="primary"
              stretch="auto"
              size="md"
              label={t("assistant.send")}
              disabled={!text.trim() || sending || running || !status.configured}
            />
          </form>
        </>
      )}
    </div>
  );
}
