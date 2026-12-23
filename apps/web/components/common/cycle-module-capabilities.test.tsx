/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EUserPermissions } from "@plane/constants";

const seen = vi.hoisted(() => ({ menu: {} as Record<string, unknown> }));

vi.mock("@/hooks/use-effective-capabilities", async (importOriginal) =>
  (await import("@/helpers/testing/capability-server")).capabilityHooks(await importOriginal())
);
vi.mock("@/hooks/store/user", async () => (await import("@/helpers/testing/capability-server")).userStoreHooks());
vi.mock("@/components/project/use-project-manager-access", async () =>
  (await import("@/helpers/testing/capability-server")).projectManagerAccessHooks()
);
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/use-app-router", () => ({ useAppRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/hooks/store/use-cycle", () => ({
  useCycle: () => ({ getCycleById: () => undefined, restoreCycle: vi.fn() }),
}));
vi.mock("@/hooks/store/use-module", () => ({
  useModule: () => ({ getModuleById: () => undefined, getModuleLevels: () => [], restoreModule: vi.fn() }),
}));
vi.mock("@/components/common/quick-actions-helper", () => {
  const capture = (props: Record<string, unknown>) => {
    seen.menu = props;
    return [];
  };
  return { useCycleMenuItems: capture, useModuleMenuItems: capture };
});
vi.mock("@/components/cycles/archived-cycles/modal", () => ({ ArchiveCycleModal: () => null }));
vi.mock("@/components/cycles/delete-modal", () => ({ CycleDeleteModal: () => null }));
vi.mock("@/components/cycles/modal", () => ({ CycleCreateUpdateModal: () => null }));
vi.mock("@/components/modules", () => ({
  ArchiveModuleModal: () => null,
  CreateUpdateModuleModal: () => null,
  DeleteModuleModal: () => null,
}));
vi.mock("@plane/blocks/context-menu", () => ({
  ContextMenu: () => null,
  getRenderableItems: () => [],
  resolveItemVariant: () => "neutral",
}));

import { CycleQuickActions } from "@/components/cycles/quick-actions";
import { ModuleQuickActions } from "@/components/modules/quick-actions";
import { resetCapabilityDoubles, server, viewer } from "@/helpers/testing/capability-server";
import { useCanRenameWorkItem } from "@/hooks/use-can-rename-work-item";

const { ADMIN, MANAGER, MEMBER } = EUserPermissions;
const parentRef = { current: null };

beforeEach(() => {
  resetCapabilityDoubles();
  seen.menu = {};
});

describe.each([
  [
    "cycle",
    "cycle.delete",
    () => <CycleQuickActions parentRef={parentRef} cycleId="c1" projectId="p1" workspaceSlug="acme" />,
  ],
  [
    "module",
    "module.delete",
    () => <ModuleQuickActions parentRef={parentRef} moduleId="m1" projectId="p1" workspaceSlug="acme" />,
  ],
] as const)("%s menu", (_name, code, menu) => {
  it("offers delete to a member the matrix grants it", () => {
    server.capabilities = { [code]: true };
    render(menu());
    expect(seen.menu.isDeletingAllowed).toBe(true);
  });

  it("hides delete from a manager the matrix refuses", () => {
    viewer.role = MANAGER;
    server.capabilities = { [code]: false };
    render(menu());
    expect(seen.menu.isDeletingAllowed).toBe(false);
  });
});

describe("renaming a work item", () => {
  const canRename = (fallback?: boolean) =>
    renderHook(() => useCanRenameWorkItem("acme", "p1", fallback)).result.current;

  it("follows a grant to a member", () => {
    viewer.role = MEMBER;
    server.capabilities = { "work_item.rename": true };
    expect(canRename()).toBe(true);
  });

  it("follows a refusal of a manager", () => {
    viewer.role = MANAGER;
    server.capabilities = { "work_item.rename": false };
    expect(canRename()).toBe(false);
    expect(canRename(true)).toBe(false);
  });

  it("is as before while the matrix is off", () => {
    server.enabled = false;
    viewer.role = ADMIN;
    expect(canRename()).toBe(true);
    viewer.role = MEMBER;
    expect(canRename()).toBe(false);
    expect(canRename(true)).toBe(true);
  });
});
