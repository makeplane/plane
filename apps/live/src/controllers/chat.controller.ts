/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Request } from "express";
import type WS from "ws";
// plane imports
import { Controller, WebSocket as WSDecorator } from "@plane/decorators";
import { logger } from "@plane/logger";
// lib
import { env } from "@/env";
import { chatHub } from "@/lib/chat-hub";
import { isAllowedChatOrigin } from "@/lib/chat-origin";
import { UserService } from "@/services/user.service";

const POLICY_VIOLATION = 1008;
// keeps proxies from closing a quiet chat
const PING_INTERVAL_MS = 30_000;

/** Server to browser only: messages are written through the API. */
@Controller("/chat")
export class ChatController {
  [key: string]: unknown;

  @WSDecorator("/")
  async handleConnection(ws: WS, req: Request) {
    ws.on("error", (error: Error) => logger.error("CHAT_CONTROLLER: WebSocket connection error:", error));
    const allowed = env.CORS_ALLOWED_ORIGINS.split(",").map((origin) => origin.trim());
    if (!isAllowedChatOrigin(req.headers.origin, req.headers.host, allowed)) {
      ws.close(POLICY_VIOLATION, "Origin not allowed");
      return;
    }

    let userId: string;
    try {
      userId = (await new UserService().currentUser(req.headers.cookie ?? "")).id;
    } catch {
      ws.close(POLICY_VIOLATION, "Not signed in");
      return;
    }
    // the browser may have left while the API answered
    if (ws.readyState !== 1) return;

    const remove = chatHub.add(userId, ws);
    ws.send(JSON.stringify({ type: "ready" }));
    const ping = setInterval(() => ws.ping(), PING_INTERVAL_MS);
    ws.on("close", () => {
      clearInterval(ping);
      remove();
    });
  }
}
