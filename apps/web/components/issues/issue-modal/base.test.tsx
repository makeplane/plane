/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PropsWithChildren } from "react";
import type { IssueFormProps } from "./form";
import { CreateUpdateIssueModalBase } from "./base";

const mocks = vi.hoisted(() => ({
  form: null as IssueFormProps | null,
  createIssue: vi.fn(),
  createRelations: vi.fn(),
  toast: vi.fn(),
  onClose: vi.fn(),
}));

vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "workspace", projectId: "platform" }) }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@plane/blocks/toast", () => ({ setToast: mocks.toast }));
vi.mock("@makeplane/propel/components/dialog", () => ({
  Dialog: ({ children }: PropsWithChildren) => children,
  DialogContent: ({ children }: PropsWithChildren) => children,
}));
vi.mock("@/hooks/context/use-issue-modal", () => ({
  useIssueModal: () => ({
    allowedProjectIds: ["platform"],
    handleCreateUpdatePropertyValues: vi.fn(),
    handleCreateSubWorkItem: vi.fn(),
  }),
}));
vi.mock("@/hooks/store/use-cycle", () => ({ useCycle: () => ({ fetchCycleDetails: vi.fn() }) }));
vi.mock("@/hooks/store/use-module", () => ({ useModule: () => ({ fetchModuleDetails: vi.fn() }) }));
vi.mock("@/hooks/store/use-issue-detail", () => ({ useIssueDetail: () => ({ fetchIssue: vi.fn() }) }));
vi.mock("@/hooks/store/use-issues", () => ({ useIssues: () => ({ issues: { createIssue: mocks.createIssue } }) }));
vi.mock("@/hooks/store/use-project", () => ({ useProject: () => ({ getProjectByIdentifier: vi.fn() }) }));
vi.mock("@/hooks/use-issue-layout-store", () => ({ useIssueStoreType: () => "PROJECT" }));
vi.mock("@/hooks/use-issues-actions", () => ({ useIssuesActions: () => ({ createIssue: mocks.createIssue }) }));
vi.mock("@/services/file.service", () => ({ FileService: vi.fn(function () {}) }));
vi.mock("@/services/issue/issue_relation.service", () => ({
  IssueRelationService: class {
    createIssueRelations = mocks.createRelations;
  },
}));
vi.mock("@/components/relations", () => ({
  useTimeLineRelationOptions: () => ({ blocked_by: { i18n_label: "Blocked by" } }),
}));
vi.mock("../create-issue-toast-action-items", () => ({ useCreateIssueToastActions: () => () => [] }));
vi.mock("./draft-issue-layout", () => ({ DraftIssueLayout: () => null }));
vi.mock("./form", () => ({
  IssueFormRoot: (props: IssueFormProps) => {
    mocks.form = props;
    return <div data-testid="issue-form" />;
  },
}));

const relation = {
  relationType: "blocked_by" as const,
  issue: { id: "ops", name: "Deploy", project__identifier: "OPS", sequence_id: 12 },
};

beforeEach(() => {
  vi.clearAllMocks();
  mocks.createIssue.mockResolvedValue({ id: "created", project_id: "platform" });
  mocks.createRelations.mockResolvedValue([{ id: "ops" }]);
});

afterEach(cleanup);

async function openForm() {
  render(<CreateUpdateIssueModalBase isOpen onClose={mocks.onClose} withDraftIssueWrapper={false} />);
  await screen.findByTestId("issue-form");
}

describe("relations after work item creation", () => {
  it("waits for the new work item ID and keeps relations out of the create payload", async () => {
    let resolveCreation!: (value: { id: string; project_id: string }) => void;
    mocks.createIssue.mockReturnValue(
      new Promise((resolve) => {
        resolveCreation = resolve;
      })
    );
    await openForm();
    const payload = { name: "New work item", project_id: "platform" };
    const submission = mocks.form!.onSubmit(payload, false, [relation]);
    expect(mocks.createIssue).toHaveBeenCalledExactlyOnceWith("platform", payload);
    expect(mocks.createRelations).not.toHaveBeenCalled();
    await act(async () => {
      resolveCreation({ id: "created", project_id: "platform" });
      await submission;
    });
    expect(mocks.createRelations).toHaveBeenCalledExactlyOnceWith("workspace", "platform", "created", {
      relation_type: "blocked_by",
      issues: ["ops"],
    });
  });

  it("completes creation and identifies failed relations without rejecting the submission", async () => {
    mocks.createRelations.mockRejectedValue(new Error("Offline"));
    await openForm();
    await act(() => mocks.form!.onSubmit({ name: "New", project_id: "platform" }, false, [relation]));
    expect(mocks.createIssue).toHaveBeenCalledTimes(1);
    expect(mocks.onClose).toHaveBeenCalled();
    expect(mocks.toast).toHaveBeenCalledWith(
      expect.objectContaining({
        type: "error",
        message: expect.stringContaining("Blocked by: OPS-12"),
      })
    );
    expect(mocks.toast).not.toHaveBeenCalledWith(expect.objectContaining({ message: "issue_creation_failed" }));
  });

  it("does not attempt relations when creating the work item fails", async () => {
    mocks.createIssue.mockRejectedValue(new Error("Creation failed"));
    await openForm();
    await act(async () => {
      await expect(mocks.form!.onSubmit({ name: "New", project_id: "platform" }, false, [relation])).rejects.toThrow(
        "Creation failed"
      );
    });
    expect(mocks.createRelations).not.toHaveBeenCalled();
    expect(mocks.onClose).not.toHaveBeenCalled();
  });
});
