/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@plane/blocks/icons", () => ({ PlaneLockup: () => null }));
vi.mock("@/components/core/page-title", () => ({ PageHead: () => null }));
vi.mock("@/hooks/store/use-instance", () => ({ useInstance: () => ({ config: { enable_signup: false } }) }));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

import { EAuthModes } from "@/helpers/authentication.helper";
import { AuthHeader } from "./header";

describe("auth header", () => {
  afterEach(cleanup);

  it.each([EAuthModes.SIGN_IN, EAuthModes.SIGN_UP])("links a visitor to plans and pricing (%s)", (type) => {
    render(<AuthHeader type={type} />);

    const link = screen.getByRole("link", { name: "auth.common.plans_and_pricing" });
    expect(link.getAttribute("href")).toBe("/pricing");
  });
});
