/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// hooks
import { useSticky } from "@/hooks/use-stickies";
// components
import { StickiesEmptyState } from "@/components/home/widgets/empty-states/stickies";
// local imports
import { StickyTile } from "../sticky/tile";
import { StickiesLoader } from "./stickies-loader";

type Props = {
  workspaceSlug: string;
};

/** The stickies of the Home page as a grid of small squares, as many to a row as fit. */
export const StickiesTiles = observer(function StickiesTiles(props: Props) {
  const { workspaceSlug } = props;
  const { getWorkspaceStickyIds, loader } = useSticky();
  const stickyIds = getWorkspaceStickyIds(workspaceSlug);

  if (loader === "init-loader") return <StickiesLoader />;
  if (loader === "loaded" && stickyIds.length === 0) return <StickiesEmptyState />;

  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(7.5rem,1fr))] gap-3 px-2">
      {stickyIds.map((stickyId) => (
        <StickyTile key={stickyId} stickyId={stickyId} workspaceSlug={workspaceSlug} />
      ))}
    </div>
  );
});
