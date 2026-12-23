/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * Test doubles for the controls that follow the role access matrix: what the server answers, and who is looking.
 * Used from `vi.mock` factories, so a test and the component it renders share the same two objects.
 */

import { EUserPermissions } from "@plane/constants";
import { getProjectManagerAccess } from "@/components/project/project-manager-access.helpers";
import { hasProjectRole } from "@/store/user/has-project-role";

export const server = { enabled: true, capabilities: {} as Record<string, boolean> };

export const viewer = { id: "me", role: EUserPermissions.MEMBER as EUserPermissions };

export const resetCapabilityDoubles = () => {
  server.enabled = true;
  server.capabilities = {};
  viewer.role = EUserPermissions.MEMBER;
};

type TCapabilityModule = typeof import("@/hooks/use-effective-capabilities");

/** The real decision, fed by `server` instead of the network. */
export const capabilityHooks = (real: TCapabilityModule) => {
  const useAnswer = () => {
    const accessAnswer = { enabled: server.enabled, capabilities: server.capabilities };
    return {
      isLoading: false,
      accessAnswer,
      hasCapability: (code: string, fallback: boolean) => real.capabilityAllowed(accessAnswer, code, fallback),
    };
  };
  return { ...real, useEffectiveCapabilities: useAnswer, useProjectCapabilities: useAnswer };
};

/** The user stores, answering for `viewer` in both the workspace and the project. */
export const userStoreHooks = () => ({
  useUser: () => ({ data: { id: viewer.id } }),
  useUserProfile: () => ({ calendarSystem: undefined }),
  useUserPermissions: () => ({
    workspaceUserInfo: {},
    allowPermissions: (allowed: number[]) => hasProjectRole(allowed, viewer.role),
    getProjectRoleByWorkspaceSlugAndProjectId: () => viewer.role,
    getWorkspaceRoleByWorkspaceSlug: () => viewer.role,
    workspaceInfoBySlug: () => ({ role: viewer.role }),
  }),
});

/** The plan has the manager role, so the role helpers answer as they do in a default installation. */
export const projectManagerAccessHooks = () => ({
  useProjectManagerAccess: () => getProjectManagerAccess(true, viewer.role),
});
