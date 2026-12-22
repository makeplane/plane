/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// services
import { MemberTimeAllocationService } from "@/services/member-time-allocation.service";
import type { TMemberTimeAllocation } from "@/services/member-time-allocation.service";

const memberTimeAllocationService = new MemberTimeAllocationService();

/** The planned time of every member of the workspace. Pass null to skip the request (for example when the plan does not include it). */
export const useMemberTimeAllocation = (workspaceSlug: string | undefined | null) => {
  const { data, error, isLoading } = useSWR(workspaceSlug ? ["workspace-time-allocation", workspaceSlug] : null, () =>
    memberTimeAllocationService.workspaceSummary(workspaceSlug as string)
  );

  const byMember = new Map<string, TMemberTimeAllocation>();
  for (const entry of data?.results ?? []) byMember.set(entry.member_id, entry);

  return { byMember, error, isLoading };
};
