/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// types
import type { TPageNavigationTabs } from "@plane/types";
// components
import { ListLayout } from "@/components/core/list";
// plane web hooks
import type { EPageStoreType } from "@/hooks/store";
import { usePageStore } from "@/hooks/store";
// local imports
import { PageListTreeNode } from "./tree-node";

type TPagesListRoot = {
  pageType: TPageNavigationTabs;
  storeType: EPageStoreType;
};

export const PagesListRoot = observer(function PagesListRoot(props: TPagesListRoot) {
  const { pageType, storeType } = props;
  // store hooks
  const { getCurrentProjectFilteredPageTreeByTab } = usePageStore(storeType);
  // derived values
  const pageTree = getCurrentProjectFilteredPageTreeByTab(pageType);

  if (!pageTree) return <></>;
  return (
    <ListLayout>
      {pageTree.rootIds.map((pageId) => (
        <PageListTreeNode
          key={pageId}
          pageId={pageId}
          childIdsByParentId={pageTree.childIdsByParentId}
          depth={0}
          storeType={storeType}
        />
      ))}
    </ListLayout>
  );
});
