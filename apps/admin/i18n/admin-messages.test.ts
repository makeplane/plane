/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { ADMIN_MESSAGES, translateAdminMessage } from "./admin-messages";

describe("admin messages", () => {
  it("has an English string for every Persian key", () => {
    const missing = Object.keys(ADMIN_MESSAGES.fa).filter(
      (key) => !(key in ADMIN_MESSAGES.en) || ADMIN_MESSAGES.en[key as keyof typeof ADMIN_MESSAGES.en] === ""
    );
    expect(missing).toEqual([]);
  });

  it("returns the message for the requested language", () => {
    expect(translateAdminMessage("en", "common.save")).toBe(ADMIN_MESSAGES.en["common.save"]);
    expect(translateAdminMessage("fa", "common.save")).toBe(ADMIN_MESSAGES.fa["common.save"]);
  });

  it("fills {placeholders} from the values given", () => {
    expect(translateAdminMessage("en", "common.range", { start: 1, end: 5, total: 9 })).toBe("1 to 5 of 9");
  });

  it("leaves placeholders untouched when no value is given", () => {
    expect(translateAdminMessage("en", "common.range")).toBe("{start} to {end} of {total}");
  });
});
