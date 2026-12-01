/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import type { PropsWithChildren, Ref } from "react";
import { IssueFormRoot } from "./form";

vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "workspace", projectId: "platform" }) }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/context/use-issue-modal", () => ({
  useIssueModal: () => ({
    selectedParentIssue: null,
    getIssueTypeIdOnProjectChange: () => null,
    handlePropertyValuesValidation: () => true,
  }),
}));
vi.mock("@/hooks/store/use-issue-detail", () => ({ useIssueDetail: () => ({ issue: { getIssueById: vi.fn() } }) }));
vi.mock("@/hooks/store/use-project", () => ({ useProject: () => ({ getProjectById: vi.fn() }) }));
vi.mock("@/hooks/store/use-project-state", () => ({ useProjectState: () => ({ getStateById: vi.fn() }) }));
vi.mock("@/hooks/store/workspace-draft", () => ({ useWorkspaceDraftIssues: () => ({ moveIssue: vi.fn() }) }));
vi.mock("@/hooks/use-platform-os", () => ({ usePlatformOS: () => ({ isMobile: false }) }));
vi.mock("@/hooks/use-project-issue-properties", () => ({
  useProjectIssueProperties: () => ({ fetchCycles: vi.fn() }),
}));
vi.mock("@makeplane/propel/components/dialog", () => {
  // Keep the mock inside Vitest's hoisted factory.
  // oxlint-disable-next-line unicorn/consistent-function-scoping
  const Container = ({ children }: PropsWithChildren) => <div>{children}</div>;
  return Object.fromEntries(
    ["DialogActions", "DialogBody", "DialogHeader", "DialogHeading", "DialogMain", "DialogTitle"].map((name) => [
      name,
      Container,
    ])
  );
});

vi.mock("@/components/issues/issue-modal/components", async () => {
  const { useImperativeHandle } = await import("react");
  const { useFormContext } = await import("react-hook-form");
  return {
    IssueTitleInput: () => {
      const { register } = useFormContext();
      return <input aria-label="Title" {...register("name")} />;
    },
    IssueProjectSelect: () => {
      const { setValue } = useFormContext();
      return (
        <button type="button" onClick={() => setValue("project_id", "operations")}>
          Change project
        </button>
      );
    },
    IssueDescriptionEditor: ({
      editorRef,
    }: {
      editorRef: Ref<{ isEditorReadyToDiscard: () => boolean; clearEditor: () => void }>;
    }) => {
      useImperativeHandle(editorRef, () => ({ isEditorReadyToDiscard: () => true, clearEditor: vi.fn() }));
      return null;
    },
    IssueParentTag: () => null,
    IssueDefaultProperties: ({
      pendingRelations,
      onRelationsChange,
    }: {
      pendingRelations: unknown[];
      onRelationsChange: (value: unknown[]) => void;
    }) => (
      <>
        <output aria-label="Selected relations">{pendingRelations.length}</output>
        <button
          type="button"
          onClick={() =>
            onRelationsChange([
              {
                relationType: "blocked_by",
                issue: { id: "ops", name: "Deploy", project__identifier: "OPS", sequence_id: 12 },
              },
            ])
          }
        >
          Select relation
        </button>
      </>
    ),
  };
});

beforeAll(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    }
  );
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function renderForm(onSubmit = vi.fn().mockResolvedValue(undefined)) {
  render(
    <IssueFormRoot
      issueTitleRef={{ current: null }}
      isCreateMoreToggleEnabled
      onAssetUpload={vi.fn()}
      onCreateMoreToggleChange={vi.fn()}
      onClose={vi.fn()}
      onSubmit={onSubmit}
      projectId="platform"
      isDraft={false}
      isDuplicateModalOpen={false}
      handleDuplicateIssueModal={vi.fn()}
    />
  );
  fireEvent.change(screen.getByLabelText("Title"), { target: { value: "New work item" } });
  fireEvent.click(screen.getByRole("button", { name: "Select relation" }));
}

describe("relation selection lifecycle", () => {
  it("clears selections after successful submission for Create more", async () => {
    const submit = vi.fn().mockResolvedValue(undefined);
    renderForm(submit);
    fireEvent.click(screen.getByRole("button", { name: "save" }));
    await waitFor(() => expect(submit).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByLabelText("Selected relations").textContent).toBe("0"));
    expect(submit.mock.calls[0][2]).toMatchObject([{ relationType: "blocked_by", issue: { id: "ops" } }]);
    expect(submit.mock.calls[0][0]).not.toHaveProperty("relations");
  });

  it("preserves selections if creation fails so the user can retry", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    renderForm(vi.fn().mockRejectedValue(new Error("Offline")));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "save" })));
    expect(screen.getByLabelText("Selected relations").textContent).toBe("1");
    expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe("New work item");
  });

  it("clears selections when the project changes", () => {
    renderForm();
    fireEvent.click(screen.getByRole("button", { name: "Change project" }));
    expect(screen.getByLabelText("Selected relations").textContent).toBe("0");
  });
});
