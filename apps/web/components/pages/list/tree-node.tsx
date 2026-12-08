/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import type { TPageTree } from "@plane/utils";
// plane web hooks
import type { EPageStoreType } from "@/hooks/store";
// local imports
import { PageListBlock } from "./block";

type Props = {
  pageId: string;
  childIdsByParentId: TPageTree["childIdsByParentId"];
  depth: number;
  storeType: EPageStoreType;
};

export const PageListTreeNode = observer(function PageListTreeNode(props: Props) {
  const { pageId, childIdsByParentId, depth, storeType } = props;
  // states
  const [isExpanded, setIsExpanded] = useState(false);
  // derived values
  const childIds = childIdsByParentId[pageId] ?? [];

  return (
    <>
      <PageListBlock
        pageId={pageId}
        storeType={storeType}
        depth={depth}
        subpageCount={childIds.length}
        isExpanded={isExpanded}
        onToggleExpanded={() => setIsExpanded((prev) => !prev)}
      />
      {isExpanded &&
        childIds.map((childId) => (
          <PageListTreeNode
            key={childId}
            pageId={childId}
            childIdsByParentId={childIdsByParentId}
            depth={depth + 1}
            storeType={storeType}
          />
        ))}
    </>
  );
});
