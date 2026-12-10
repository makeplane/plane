/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { OutgoingMessage } from "@hocuspocus/server";
import type { beforeHandleMessagePayload } from "@hocuspocus/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("@plane/editor/lib", () => ({ DocumentCollaborativeEvents: {} }));

import { beforeHandleMessage } from "@/lib/stateless";

const payload = (message: OutgoingMessage) => ({ update: message.toUint8Array() }) as beforeHandleMessagePayload;

describe("beforeHandleMessage", () => {
  it("rejects a client-sent BroadcastStateless message", async () => {
    const message = new OutgoingMessage("page").writeBroadcastStateless("locked");
    await expect(beforeHandleMessage(payload(message))).rejects.toThrow();
  });

  it("lets a Stateless message through to onStateless", async () => {
    const message = new OutgoingMessage("page").writeStateless("locked");
    await expect(beforeHandleMessage(payload(message))).resolves.toBeUndefined();
  });
});
