/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { EAdminAuthErrorCodes } from "@plane/constants";

import { authErrorHandler } from "@/app/(all)/(home)/auth-helpers";
import { translateAdminMessage, type TAdminMessageKey } from "@/i18n/admin-messages";

afterEach(cleanup);

const fa = (key: TAdminMessageKey, values?: Record<string, string | number>) =>
  translateAdminMessage("fa", key, values);

const codes = Object.values(EAdminAuthErrorCodes);

describe("sign-in error messages", () => {
  it.each(codes)("explains error %s in Persian, title and message", (code) => {
    const info = authErrorHandler(code, fa);

    expect(info?.title).toMatch(/[\u0600-\u06FF]/);
    const { container } = render(<MemoryRouter>{info?.message}</MemoryRouter>);
    expect(container.textContent).toMatch(/[\u0600-\u06FF]/);
    expect(container.textContent).not.toContain("{");
  });
});
