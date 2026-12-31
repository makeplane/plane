/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getInviteErrorMessage } from "./invitation.helper";

const t = (key: string, params?: Record<string, unknown>) =>
  [key.split(".").pop(), params && JSON.stringify(params)].filter(Boolean).join(" ");

describe("getInviteErrorMessage", () => {
  it.each([
    ["too many emails in one request", { error_code: 4801, error: "English text" }, 'too_many_emails {"limit":50}'],
    ["a role above the sender's", { error_code: 4802, error: "English text" }, "role_too_high"],
    ["an existing member", { error_code: 4803, error: "English text", workspace_users: [] }, "already_member"],
    ["an invalid email", { error_code: 4804, error: "English text" }, "invalid"],
    [
      "too many requests in an hour",
      { error_code: 5900, error_message: "RATE_LIMIT_EXCEEDED" },
      'too_many_requests {"limit":30}',
    ],
    ["a code sent as a string", { error_code: "5900" }, 'too_many_requests {"limit":30}'],
  ])("gives the reason for %s", (_, error, expected) => {
    expect(getInviteErrorMessage(error, t)).toBe(expected);
  });

  it.each([
    ["a refusal without a code", { error: "English text" }],
    ["a permission refusal", { detail: "English text" }],
    ["another code", { error_code: 4091, error: "English text" }],
    ["a response that is not JSON", "<h1>Server Error</h1>"],
    ["no response body", undefined],
    ["a network error", new Error("Network Error")],
  ])("gives the generic message for %s", (_, error) => {
    expect(getInviteErrorMessage(error, t)).toBe("something_went_wrong_please_try_again");
  });
});
