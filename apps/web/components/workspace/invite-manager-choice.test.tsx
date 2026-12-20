/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, render, renderHook, screen } from "@testing-library/react";
import type { Control, FieldArrayWithId, FormState } from "react-hook-form";
import { useController } from "react-hook-form";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/components/home/home-tabs-access", () => ({
  useWorkspaceFeatureAccess: () => ({ allowed: true }),
}));
vi.mock("@/hooks/store/user", () => ({
  useUserPermissions: () => ({ workspaceInfoBySlug: () => ({ role: 20 }) }),
}));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@plane/blocks/select", () => ({
  Select: Object.assign(
    ({ getValues }: { getValues: () => { label: string }[] }) => (
      <div data-testid="offered">
        {getValues()
          .map((option) => option.label)
          .join(",")}
      </div>
    ),
    { Trigger: () => null }
  ),
}));
vi.mock("react-hook-form", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-hook-form")>()),
  Controller: ({ name, render: renderField }: { name: string; render: (args: object) => React.ReactNode }) =>
    name.endsWith(".role") ? renderField({ field: { value: 18, onChange: vi.fn() } }) : null,
}));

import { InvitationFields } from "@/components/workspace/invite-modal/fields";
import type { InvitationFormValues } from "@/hooks/use-workspace-invitation";
import { useWorkspaceInvitationActions } from "@/hooks/use-workspace-invitation";

describe("inviting a future manager to the workspace", () => {
  it("offers Manager to a workspace admin", () => {
    render(
      <InvitationFields
        workspaceSlug="acme"
        fields={[{ id: "a" }] as FieldArrayWithId<InvitationFormValues, "emails", "id">[]}
        control={{} as Control<InvitationFormValues>}
        formState={{ errors: {} } as FormState<InvitationFormValues>}
        remove={vi.fn()}
      />
    );

    expect(screen.getByTestId("offered").textContent).toBe("Guest,Member,Manager,Admin");
  });

  it("sends the choice as a member who is a manager by default", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    const { result } = renderHook(() => {
      const form = useWorkspaceInvitationActions({ onSubmit, onClose: vi.fn() });
      const email = useController({ control: form.control, name: "emails.0.email" });
      const role = useController({ control: form.control, name: "emails.0.role" });
      return { form, email, role };
    });
    act(() => {
      result.current.email.field.onChange("lead@plane.so");
      result.current.role.field.onChange(18);
    });

    await act(async () => result.current.form.onFormSubmit());

    expect(onSubmit).toHaveBeenCalledWith({
      emails: [{ email: "lead@plane.so", role: 15, default_project_manager: true, workspace_role: null }],
    });
  });
});
