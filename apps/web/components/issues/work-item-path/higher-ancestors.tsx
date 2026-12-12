/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Fragment } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
// local imports
import { useWorkItemAncestors } from "./use-work-item-ancestors";

type Props = {
  workspaceSlug: string;
  issueId: string;
};

/**
 * The part of the path above the direct parent, which `IssueParentDetail` shows with its own menu.
 * The separators are siblings of the links, so a long path wraps with its container.
 */
export const WorkItemHigherAncestors = observer(function WorkItemHigherAncestors(props: Props) {
  const { workspaceSlug, issueId } = props;
  const ancestors = useWorkItemAncestors(workspaceSlug, issueId).slice(0, -1);

  return (
    <>
      {ancestors.map((ancestor) => (
        <Fragment key={ancestor.id}>
          <Link
            href={ancestor.href}
            title={ancestor.name}
            className="shrink-0 rounded-sm whitespace-nowrap text-tertiary hover:text-primary hover:underline"
          >
            {ancestor.label}
          </Link>
          <span className="text-tertiary" aria-hidden>
            /
          </span>
        </Fragment>
      ))}
    </>
  );
});
