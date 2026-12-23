/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { validateSlug, validateWorkspaceName } from "@plane/utils";

import { translateAdminMessage, type TAdminMessageKey } from "@/i18n/admin-messages";
import { translateValidation } from "./workspace-validation";

const fa = (key: TAdminMessageKey) => translateAdminMessage("fa", key);

// one input per rejecting branch of the two shared validators
const BAD_NAMES = ["", "x".repeat(81), "a<b", "a@b", "---"];
const BAD_SLUGS = ["", "x".repeat(49), "a<b", "a b"];

describe("translateValidation", () => {
  it.each(BAD_NAMES)("shows the workspace name error for %j in Persian", (name) => {
    const english = validateWorkspaceName(name, true);
    expect(typeof english).toBe("string");

    const shown = translateValidation(english, fa);
    expect(shown).not.toBe(english);
    expect(shown).toMatch(/[\u0600-\u06FF]/);
  });

  it.each(BAD_SLUGS)("shows the URL error for %j in Persian", (slug) => {
    const english = validateSlug(slug);
    expect(typeof english).toBe("string");

    const shown = translateValidation(english, fa);
    expect(shown).not.toBe(english);
    expect(shown).toMatch(/[\u0600-\u06FF]/);
  });

  it("lets a valid value through", () => {
    expect(translateValidation(validateSlug("my-team"), fa)).toBe(true);
  });

  it("keeps a message it does not know rather than hiding it", () => {
    expect(translateValidation("Some new rule", fa)).toBe("Some new rule");
  });
});
