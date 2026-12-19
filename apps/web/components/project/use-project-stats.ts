/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo } from "react";
import useSWR from "swr";
import type { TProjectAnalyticsCount } from "@plane/types";
import { useProject } from "@/hooks/store/use-project";

/**
 * The work item, member, module and cycle counts of every project of a workspace. Every card asks
 * with the same key, so SWR sends one request for the whole list.
 */
export const useProjectStats = (workspaceSlug: string | undefined) => {
  const { fetchProjectAnalyticsCount } = useProject();
  const { data } = useSWR(
    workspaceSlug ? ["projectCardStats", workspaceSlug] : null,
    workspaceSlug ? () => fetchProjectAnalyticsCount(workspaceSlug) : null,
    { revalidateOnFocus: false }
  );
  const byProject = useMemo(
    () => new Map<string, TProjectAnalyticsCount>((data ?? []).map((stats) => [stats.id, stats])),
    [data]
  );
  return { isLoaded: data !== undefined, getStats: (projectId: string) => byProject.get(projectId) };
};
