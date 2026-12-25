/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { AiStar1Outline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
// local imports
import { AssistantPanel } from "./panel";
import { aiAssistantService } from "./shared";

/** The floating button of the assistant, on every page of a workspace whose plan has it. */
export function AssistantDock({ workspaceSlug }: { workspaceSlug: string }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  // remembered per workspace while the page lives, so closing the panel does not lose the chat
  const [current, setCurrent] = useState<Record<string, string | null>>({});
  const { data: status, mutate } = useSWR(["AI_ASSISTANT", workspaceSlug], () =>
    aiAssistantService.status(workspaceSlug)
  );

  if (!status?.enabled) return null;

  return (
    <div className="fixed end-4 bottom-4 z-30 flex flex-col items-end gap-2">
      {open && (
        <AssistantPanel
          key={workspaceSlug}
          workspaceSlug={workspaceSlug}
          status={status}
          conversationId={current[workspaceSlug] ?? null}
          setConversationId={(id) => setCurrent((value) => ({ ...value, [workspaceSlug]: id }))}
          onStatusChange={() => mutate()}
          onClose={() => setOpen(false)}
        />
      )}
      <button
        type="button"
        className="shadow-lg grid size-12 place-items-center rounded-full bg-accent-primary text-on-color"
        aria-label={t("assistant.title")}
        aria-expanded={open}
        title={t("assistant.title")}
        onClick={() => {
          setOpen((value) => !value);
          if (!open) void mutate();
        }}
      >
        <AiStar1Outline className="size-6" />
      </button>
    </div>
  );
}
