/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import type {
  DropTargetRecord,
  DragLocationHistory,
} from "@atlaskit/pragmatic-drag-and-drop/dist/types/internal-types";
import type { ElementDragPayload } from "@atlaskit/pragmatic-drag-and-drop/element/adapter";
import { observer } from "mobx-react";
import { usePathname } from "next/navigation";
import Masonry from "react-masonry-component";

// plane imports
import { EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { EUserWorkspaceRoles } from "@plane/types";
// components
import { StickiesEmptyState } from "@/components/home/widgets/empty-states/stickies";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { useSticky } from "@/hooks/use-stickies";
// local imports
import { useStickyOperations } from "../sticky/use-operations";
import { StickiesLoader } from "./stickies-loader";
import { StickyDNDWrapper } from "./sticky-dnd-wrapper";
import { getInstructionFromPayload } from "./sticky.helpers";

type TStickiesLayout = {
  workspaceSlug: string;
  intersectionElement?: React.ReactNode | null;
};

type TProps = TStickiesLayout & {
  columnCount: number;
  containerWidth: number | null;
};

const getColumnCount = (width: number | null): number => {
  if (width === null) return 4;

  if (width < 640) return 2; // sm
  if (width < 850) return 3; // md
  if (width < 1024) return 4; // lg
  if (width < 1280) return 5; // xl
  return 6; // 2xl and above
};

export const StickiesList = observer(function StickiesList(props: TProps) {
  const { workspaceSlug, intersectionElement, columnCount, containerWidth } = props;
  // navigation
  const pathname = usePathname();
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { getWorkspaceStickyIds, toggleShowNewSticky, searchQuery, loader } = useSticky();
  const { allowPermissions } = useUserPermissions();
  // sticky operations
  const { stickyOperations } = useStickyOperations({ workspaceSlug: workspaceSlug?.toString() });
  // derived values
  const workspaceStickyIds = getWorkspaceStickyIds(workspaceSlug?.toString());
  const itemWidth = `${100 / columnCount}%`;
  const totalRows = Math.ceil(workspaceStickyIds.length / columnCount);
  const isStickiesPage = pathname?.includes("stickies");
  const hasGuestLevelPermissions = allowPermissions(
    [EUserWorkspaceRoles.ADMIN, EUserWorkspaceRoles.MEMBER, EUserWorkspaceRoles.GUEST],
    EUserPermissionsLevel.WORKSPACE
  );
  const masonryRef = useRef<any>(null);
  const stickyLayoutKey = workspaceStickyIds.join(",");

  const handleLayout = () => {
    if (masonryRef.current) {
      // Force reflow
      masonryRef.current.performLayout();
    }
  };

  // Masonry measures once on mount. If that happens before the container
  // width is known, or after column count / item list changes, notes stack
  // in a single column until something else calls performLayout (e.g. add).
  // containerWidth is a dependency too: the measured width changes on every
  // resize, including the ones that stay inside one column-count breakpoint.
  useEffect(() => {
    if (loader !== "loaded") return;
    const frame = requestAnimationFrame(() => {
      masonryRef.current?.performLayout?.();
    });
    return () => cancelAnimationFrame(frame);
  }, [columnCount, stickyLayoutKey, loader, containerWidth]);

  // Function to determine if an item is in first or last row
  const getRowPositions = (index: number) => {
    const currentRow = Math.floor(index / columnCount);
    return {
      isInFirstRow: currentRow === 0,
      isInLastRow: currentRow === totalRows - 1 || index >= workspaceStickyIds.length - columnCount,
    };
  };

  const handleDrop = (self: DropTargetRecord, source: ElementDragPayload, location: DragLocationHistory) => {
    const dropTargets = location?.current?.dropTargets ?? [];
    if (!dropTargets || dropTargets.length <= 0) return;

    const dropTarget = dropTargets[0];
    if (!dropTarget?.data?.id || !source.data?.id) return;

    const instruction = getInstructionFromPayload(dropTarget, source, location);
    const droppedId = dropTarget.data.id;
    const sourceId = source.data.id;

    try {
      if (!instruction || !droppedId || !sourceId) return;
      stickyOperations.updatePosition(workspaceSlug, sourceId as string, droppedId as string, instruction);
    } catch (error) {
      console.error("Error reordering sticky:", error);
    }
  };

  if (loader === "init-loader") {
    return <StickiesLoader />;
  }

  if (loader === "loaded" && workspaceStickyIds.length === 0) {
    return (
      <div className="grid size-full place-items-center px-2">
        {isStickiesPage ? (
          <>
            {searchQuery ? (
              <EmptyStateDetailed
                assetKey="search"
                title={t("stickies.empty_state.search.title")}
                description={t("stickies.empty_state.search.description")}
              />
            ) : (
              <EmptyStateDetailed
                assetKey="stickies"
                title={t("stickies.empty_state.general.title")}
                description={t("stickies.empty_state.general.description")}
                actions={[
                  {
                    label: t("stickies.empty_state.general.primary_button.text"),
                    variant: "primary",
                    onClick: () => {
                      toggleShowNewSticky(true);
                      stickyOperations.create();
                    },
                    disabled: !hasGuestLevelPermissions,
                  },
                ]}
              />
            )}
          </>
        ) : (
          <StickiesEmptyState />
        )}
      </div>
    );
  }

  return (
    <div className="transition-opacity duration-300 ease-in-out">
      {/* @ts-expect-error type mismatch here */}
      <Masonry elementType="div" ref={masonryRef}>
        {workspaceStickyIds.map((stickyId, index) => {
          const { isInFirstRow, isInLastRow } = getRowPositions(index);
          return (
            <StickyDNDWrapper
              key={stickyId}
              stickyId={stickyId}
              workspaceSlug={workspaceSlug.toString()}
              itemWidth={itemWidth}
              handleDrop={handleDrop}
              isLastChild={index === workspaceStickyIds.length - 1}
              isInFirstRow={isInFirstRow}
              isInLastRow={isInLastRow}
              handleLayout={handleLayout}
            />
          );
        })}
        {intersectionElement && <div style={{ width: itemWidth }}>{intersectionElement}</div>}
      </Masonry>
    </div>
  );
});

export function StickiesLayout(props: TStickiesLayout) {
  // states
  const [containerWidth, setContainerWidth] = useState<number | null>(null);
  // refs
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref?.current) return;

    setContainerWidth(ref?.current.offsetWidth);

    const resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        setContainerWidth(entry.contentRect.width);
      }
    });

    resizeObserver.observe(ref?.current);
    return () => resizeObserver.disconnect();
  }, []);

  const columnCount = getColumnCount(containerWidth);

  return (
    <div ref={ref} className="size-full">
      {containerWidth !== null && <StickiesList {...props} columnCount={columnCount} containerWidth={containerWidth} />}
    </div>
  );
}
