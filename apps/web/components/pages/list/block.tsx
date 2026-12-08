/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef } from "react";
import { observer } from "mobx-react";
import { Logo } from "@plane/blocks/emoji-icon-picker";
import { ChevronRightOutline, PagesOutline } from "@makeplane/propel/icons";
// plane imports
import { cn, getPageName } from "@plane/utils";
// components
import { ListItem } from "@/components/core/list";
import { BlockItemAction } from "@/components/pages/list/block-item-action";
// hooks
import { usePlatformOS } from "@/hooks/use-platform-os";
// plane web hooks
import type { EPageStoreType } from "@/hooks/store";
import { usePage } from "@/hooks/store";

type TPageListBlock = {
  pageId: string;
  storeType: EPageStoreType;
  /** nesting level in the page tree, 0 for a top level page */
  depth?: number;
  subpageCount?: number;
  isExpanded?: boolean;
  onToggleExpanded?: () => void;
};

// indent per tree level, capped so deep trees do not push the title off small screens
const INDENT_PER_LEVEL_PX = 20;
const MAX_INDENT_LEVELS = 6;

export const PageListBlock = observer(function PageListBlock(props: TPageListBlock) {
  const { pageId, storeType, depth = 0, subpageCount = 0, isExpanded = false, onToggleExpanded } = props;
  // refs
  const parentRef = useRef(null);
  // hooks
  const page = usePage({
    pageId,
    storeType,
  });
  const { isMobile } = usePlatformOS();
  // handle page check
  if (!page) return null;
  // derived values
  const { name, logo_props, getRedirectionLink } = page;

  return (
    <ListItem
      prependTitleElement={
        <span className="flex items-center gap-1">
          {depth > 0 && (
            <span
              aria-hidden
              className="shrink-0"
              style={{ width: Math.min(depth, MAX_INDENT_LEVELS) * INDENT_PER_LEVEL_PX }}
            />
          )}
          {subpageCount > 0 && onToggleExpanded ? (
            <button
              type="button"
              className="grid size-5 shrink-0 place-items-center rounded-sm text-icon-secondary hover:bg-layer-transparent-hover"
              aria-label={`${isExpanded ? "Collapse" : "Expand"} ${subpageCount} subpage${subpageCount === 1 ? "" : "s"}`}
              aria-expanded={isExpanded}
              // the row is a link: keep the toggle from navigating
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                onToggleExpanded();
              }}
            >
              <ChevronRightOutline className={cn("size-3.5 transition-transform", { "rotate-90": isExpanded })} />
            </button>
          ) : (
            <span aria-hidden className="size-5 shrink-0" />
          )}
          <span className="grid size-6 shrink-0 place-items-center">
            {logo_props?.in_use ? (
              <Logo logo={logo_props} size={16} type="lucide" />
            ) : (
              <PagesOutline className="size-4 text-tertiary" />
            )}
          </span>
        </span>
      }
      title={getPageName(name)}
      leftElementClassName="gap-2"
      itemLink={getRedirectionLink()}
      actionableItems={<BlockItemAction page={page} parentRef={parentRef} storeType={storeType} />}
      isMobile={isMobile}
      parentRef={parentRef}
    />
  );
});
