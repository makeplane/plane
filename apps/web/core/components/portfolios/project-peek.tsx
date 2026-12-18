/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { CloseIcon } from "@plane/propel/icons";
import { usePortfolio } from "./use-portfolios";

type Props = { workspaceSlug: string; portfolioId: string; projectId: string; onClose: () => void };

// Minimal placeholder; the full side panel is built in task pf-web-b.
export function PortfolioProjectPeek({ workspaceSlug, portfolioId, projectId, onClose }: Props) {
  const { data } = usePortfolio(workspaceSlug, portfolioId);
  const project = data?.projects?.find((p) => p.id === projectId);
  return (
    <aside
      aria-label="Chi tiết dự án"
      className="fixed inset-y-0 right-0 z-20 flex w-full flex-col gap-3 border-l border-subtle bg-surface-1 p-5 shadow-raised-200 md:w-[420px]"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="truncate text-16 font-medium text-primary">{project?.name ?? "Dự án"}</h2>
        <button type="button" aria-label="Đóng" onClick={onClose} className="text-secondary hover:text-primary">
          <CloseIcon className="size-4" />
        </button>
      </div>
    </aside>
  );
}
