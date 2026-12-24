/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { LIVE_BASE_PATH, LIVE_BASE_URL } from "@plane/constants";
import type { TChatEvent } from "@plane/types";
import { useChat } from "@/hooks/store/use-chat";
import { useWorkspaceFeatureFlag } from "@/hooks/use-workspace-feature-flag";
import { chatSocketUrl } from "@/store/chat.helpers";

const FIRST_DELAY_MS = 1000;
const MAX_DELAY_MS = 30_000;

/** Keeps the chat of the open workspace current. Mount it once per workspace. */
export function useChatSocket(workspaceSlug: string) {
  const chat = useChat();
  const isEnabled = useWorkspaceFeatureFlag(workspaceSlug)("chat");

  useEffect(() => {
    if (!isEnabled) return;
    let socket: WebSocket | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let delay = FIRST_DELAY_MS;
    let closed = false;
    const catchUp = () => void chat.catchUp(workspaceSlug).catch((error) => console.error(error));

    const connect = () => {
      socket = new WebSocket(chatSocketUrl(LIVE_BASE_URL ?? "", LIVE_BASE_PATH ?? "", window.location.origin));
      socket.addEventListener("message", (message) => {
        try {
          const event = JSON.parse(message.data) as TChatEvent | { type: "ready" };
          // only now is it listening: an accepted connection may still be refused
          if (event.type === "ready") {
            delay = FIRST_DELAY_MS;
            catchUp();
            return;
          }
          chat.applyEvent(workspaceSlug, event);
        } catch (error) {
          console.error("Ignored a chat event", error);
        }
      });
      socket.addEventListener("close", () => {
        if (closed) return;
        timer = setTimeout(connect, delay);
        delay = Math.min(delay * 2, MAX_DELAY_MS);
      });
    };
    const onVisible = () => {
      if (document.visibilityState === "visible") catchUp();
    };

    // the lists do not wait for the socket
    catchUp();
    connect();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      closed = true;
      clearTimeout(timer);
      socket?.close();
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [workspaceSlug, isEnabled, chat]);
}
