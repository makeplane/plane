/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getInviteLimitMessage } from "./invitation.helper";

const t = (key: string, params?: Record<string, unknown>) => `${key.split(".").pop()} ${JSON.stringify(params)}`;

describe("getInviteLimitMessage", () => {
  it.each([
    ["too many emails in one request", { error_code: 4801, error: "English text" }, 'too_many_emails {"limit":50}'],
    [
      "too many requests in an hour",
      { error_code: 5900, error_message: "RATE_LIMIT_EXCEEDED" },
      'too_many_requests {"limit":30}',
    ],
    ["a code sent as a string", { error_code: "5900" }, 'too_many_requests {"limit":30}'],
  ])("names the limit for %s", (_, error, expected) => {
    expect(getInviteLimitMessage(error, t)).toBe(expected);
  });

  it.each([
    ["another refusal", { error: "Some users are already member of workspace" }],
    ["another code", { error_code: 4091 }],
    ["no response body", undefined],
    ["a network error", new Error("Network Error")],
  ])("returns undefined for %s", (_, error) => {
    expect(getInviteLimitMessage(error, t)).toBeUndefined();
  });
});
