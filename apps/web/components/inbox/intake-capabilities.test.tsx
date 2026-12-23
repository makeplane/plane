/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EUserPermissions } from "@plane/constants";

const seen = vi.hoisted(() => ({ actions: {} as Record<string, unknown>, creator: "other" }));

vi.mock("@/hooks/use-effective-capabilities", async (importOriginal) =>
  (await import("@/helpers/testing/capability-server")).capabilityHooks(await importOriginal())
);
vi.mock("@/hooks/store/user", async () => (await import("@/helpers/testing/capability-server")).userStoreHooks());
vi.mock("@/components/project/use-project-manager-access", async () =>
  (await import("@/helpers/testing/capability-server")).projectManagerAccessHooks()
);
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/store/use-project", () => ({
  useProject: () => ({ getPartialProjectById: () => undefined, getProjectById: () => ({ identifier: "APP" }) }),
}));
vi.mock("@/hooks/store/use-project-inbox", () => ({
  useProjectInbox: () => ({ currentTab: "open", deleteInboxIssue: vi.fn(), filteredInboxIssueIds: ["i1"] }),
}));
vi.mock("@/hooks/use-app-router", () => ({ useAppRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/components/issues/issue-modal/modal", () => ({ CreateUpdateIssueModal: () => null }));
vi.mock("@/components/issues/issue-update-status", () => ({ NameDescriptionUpdateStatus: () => null }));
vi.mock("@/components/inbox/inbox-issue-status", () => ({ InboxIssueStatus: () => null }));
vi.mock("@/components/inbox/modals/decline-issue-modal", () => ({ DeclineIssueModal: () => null }));
vi.mock("@/components/inbox/modals/delete-issue-modal", () => ({ DeleteInboxIssueModal: () => null }));
vi.mock("@/components/inbox/modals/select-duplicate", () => ({ SelectDuplicateInboxIssueModal: () => null }));
vi.mock("@/components/inbox/modals/snooze-issue-modal", () => ({ InboxIssueSnoozeModal: () => null }));
vi.mock("@/components/inbox/content/inbox-issue-mobile-header", () => ({
  InboxIssueActionsMobileHeader: (props: Record<string, unknown>) => {
    seen.actions = props;
    return null;
  },
}));

import { InboxIssueActionsHeader } from "@/components/inbox/content/inbox-issue-header";
import { resetCapabilityDoubles, server, viewer } from "@/helpers/testing/capability-server";
import type { IInboxIssueStore } from "@/store/inbox/inbox-issue.store";

const open = () =>
  render(
    <InboxIssueActionsHeader
      workspaceSlug="acme"
      projectId="p1"
      inboxIssue={
        {
          status: -2,
          issue: { id: "i1", project_id: "p1", created_by: seen.creator, sequence_id: 1 },
        } as unknown as IInboxIssueStore
      }
      isSubmitting="saved"
      isMobileSidebar={false}
      setIsMobileSidebar={vi.fn()}
      isNotificationEmbed={false}
    />
  );
const accept = () => screen.queryByRole("button", { name: "inbox_issue.actions.accept" });
const decline = () => screen.queryByRole("button", { name: "inbox_issue.actions.decline" });

beforeEach(() => {
  resetCapabilityDoubles();
  seen.actions = {};
  seen.creator = "other";
});

describe("intake actions", () => {
  it("offers triage to a manager granted it", () => {
    viewer.role = EUserPermissions.MANAGER;
    server.capabilities = { "intake.decide": true };
    open();
    expect(accept()).not.toBeNull();
    expect(decline()).not.toBeNull();
    expect(seen.actions.isProjectAdmin).toBe(true);
    expect(seen.actions.canDelete).toBe(true);
  });

  it("hides triage and delete from a manager refused it", () => {
    viewer.role = EUserPermissions.MANAGER;
    server.capabilities = { "intake.decide": false };
    open();
    expect(accept()).toBeNull();
    expect(decline()).toBeNull();
    expect(seen.actions.canMarkAsDuplicate).toBe(false);
    expect(seen.actions.canDelete).toBe(false);
  });

  it("hides delete from a creator refused withdrawing their own", () => {
    seen.creator = "me";
    server.capabilities = { "intake.decide": false, "intake.withdraw_own": false };
    open();
    expect(seen.actions.canDelete).toBe(false);
  });

  it("is as before while the matrix is off", () => {
    server.enabled = false;
    open();
    // shown to every editor, a click explains the refusal
    expect(accept()).not.toBeNull();
    expect(seen.actions.isProjectAdmin).toBe(false);
  });
});
