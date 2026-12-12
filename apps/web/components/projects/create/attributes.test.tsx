/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { FormProvider, useForm } from "react-hook-form";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { IProject } from "@plane/types";
import { ProjectAttributes } from "./attributes";
import { getProjectFormValues } from "./utils";

vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme" }) }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@plane/blocks/select", () => ({ Select: Object.assign(() => null, { Trigger: () => null }) }));
vi.mock("@/components/dropdowns/member/member-select", () => ({ MemberSelect: () => null }));
vi.mock("@/components/project/project-network-icon", () => ({ ProjectNetworkIcon: () => null }));
vi.mock("@/components/project/currency/select-field", () => ({ CurrencySelectField: () => null }));
vi.mock("@/components/global", () => ({
  TimezoneSelect: ({ value }: { value?: string }) => <output>{value}</output>,
}));
vi.mock("@/hooks/use-workspace-feature-flag", () => ({ useWorkspaceFeatureFlag: () => () => true }));
vi.mock("@/hooks/store/use-workspace", () => ({
  useWorkspace: () => ({ currentWorkspace: { timezone: "Asia/Tehran" } }),
}));

afterEach(cleanup);

function Form() {
  const methods = useForm<IProject>({ defaultValues: getProjectFormValues() });
  return (
    <FormProvider {...methods}>
      <ProjectAttributes />
    </FormProvider>
  );
}

describe("ProjectAttributes", () => {
  it("shows the workspace's timezone until another one is picked", () => {
    render(<Form />);
    expect(screen.getByRole("status").textContent).toBe("Asia/Tehran");
  });

  it("sends no timezone of its own, so the server gives the project the workspace's", () => {
    expect(getProjectFormValues()).not.toHaveProperty("timezone");
  });
});
