/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EPageAccess, EUserPermissions } from "@plane/constants";

const seen = vi.hoisted(() => ({ items: [] as { key: string; shouldRender?: boolean }[] }));

vi.mock("@/hooks/use-effective-capabilities", async (importOriginal) =>
  (await import("@/helpers/testing/capability-server")).capabilityHooks(await importOriginal())
);
vi.mock("@/hooks/store/user", async () => {
  const doubles = await import("@/helpers/testing/capability-server");
  const stores = doubles.userStoreHooks();
  return {
    ...stores,
    useUser: () => ({
      data: { id: doubles.viewer.id },
      canPerformAnyCreateAction: true,
      permission: { allowPermissions: stores.useUserPermissions().allowPermissions },
    }),
  };
});
vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme", projectId: "p1" }) }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/use-page-operations", () => ({ usePageOperations: () => ({ pageOperations: {} }) }));
vi.mock("@/hooks/use-page-flag", () => ({ usePageFlag: () => ({ isMovePageEnabled: false }) }));
vi.mock("@/components/pages/modals/delete-page-modal", () => ({ DeletePageModal: () => null }));
vi.mock("@plane/blocks/context-menu", () => ({
  ContextMenu: (props: { items: typeof seen.items }) => {
    seen.items = props.items;
    return null;
  },
  getRenderableItems: () => [],
  resolveItemVariant: () => "neutral",
}));
vi.mock("@/hooks/store/use-instance", () => ({ useInstance: () => ({ config: {} }) }));
vi.mock("@/hooks/store/use-command-palette", () => ({ useCommandPalette: () => ({}) }));
vi.mock("@/hooks/store/use-project", () => ({
  useProject: () => ({ workspaceProjectIds: ["p1"], getPartialProjectById: () => ({ page_view: true }) }),
}));

import { PageActions } from "@/components/pages/dropdowns/actions";
import { usePowerKCreationCommandsRecord } from "@/components/power-k/config/creation/command";
import type { TPowerKContext } from "@/components/power-k/core/types";
import { resetCapabilityDoubles, server, viewer } from "@/helpers/testing/capability-server";
import type { TPageInstance } from "@/store/pages/base-page";

const { MEMBER, GUEST } = EUserPermissions;

beforeEach(() => {
  resetCapabilityDoubles();
  seen.items = [];
});

/** Whether the "make a copy" entry shows for a page, given what the page store alone would answer. */
const canCopy = (page: { access?: EPageAccess; isOwner?: boolean; fromStore?: boolean } = {}) => {
  render(
    <PageActions
      optionsOrder={["make-a-copy"]}
      parentRef={{ current: null }}
      storeType={"PROJECT_PAGE" as never}
      page={
        {
          access: page.access ?? EPageAccess.PUBLIC,
          isCurrentUserOwner: page.isOwner ?? false,
          canCurrentUserDuplicatePage: page.fromStore ?? true,
          project_ids: ["p1"],
        } as unknown as TPageInstance
      }
    />
  );
  return seen.items.find((item) => item.key === "make-a-copy")?.shouldRender;
};

const commands = () => renderHook(() => usePowerKCreationCommandsRecord()).result.current;
const inProject = { params: { workspaceSlug: "acme", projectId: "p1" } } as unknown as TPowerKContext;
const canCreatePage = () => commands().create_page.isVisible?.(inProject);

describe("copying a page", () => {
  it("is offered to a guest the matrix grants page creation", () => {
    server.capabilities = { "page.create": true };
    expect(canCopy({ fromStore: false })).toBe(true);
  });

  it("is hidden from a member the matrix refuses", () => {
    server.capabilities = { "page.create": false };
    expect(canCopy()).toBe(false);
  });

  it("keeps another person's private page to its owner", () => {
    server.capabilities = { "page.create": true };
    expect(canCopy({ access: EPageAccess.PRIVATE })).toBe(false);
    expect(canCopy({ access: EPageAccess.PRIVATE, isOwner: true })).toBe(true);
  });

  it("is as before while the matrix is off", () => {
    server.enabled = false;
    expect(canCopy({ access: EPageAccess.PRIVATE })).toBe(true);
    expect(canCopy({ fromStore: false })).toBe(false);
  });
});

describe("creating a page from the command palette", () => {
  it("is offered to a guest the matrix grants it", () => {
    viewer.role = GUEST;
    server.capabilities = { "page.create": true };
    expect(canCreatePage()).toBe(true);
  });

  it("is hidden from a member the matrix refuses", () => {
    viewer.role = MEMBER;
    server.capabilities = { "page.create": false };
    expect(canCreatePage()).toBe(false);
  });
});

describe("creating a project from the command palette", () => {
  const canCreateProject = () => commands().create_project.isVisible?.(inProject);

  it("is offered to a guest the matrix grants it", () => {
    viewer.role = GUEST;
    server.capabilities = { "project.create": true };
    expect(canCreateProject()).toBe(true);
  });

  it("is hidden from a member the matrix refuses", () => {
    server.capabilities = { "project.create": false };
    expect(canCreateProject()).toBe(false);
  });
});
