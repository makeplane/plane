/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
import { useParams } from "next/navigation";
// plane imports
import { BlockedIcon } from "@plane/blocks/icons";
import { useTranslation } from "@plane/i18n";
import { generateWorkItemLink } from "@plane/utils";
// local imports
import { useWorkItemBlockers } from "./use-work-item-blockers";

/** On the work item page: what it is waiting for, with a link to each. */
export function WorkItemBlockedBy({ issueId }: { issueId: string }) {
  const { t } = useTranslation();
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString();
  const { blocked_by: blockers } = useWorkItemBlockers(slug, issueId);

  if (!slug || blockers.length === 0) return null;

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md bg-danger-subtle px-3 py-2 text-body-xs-medium">
      <span className="flex items-center gap-1.5 text-danger-primary">
        <BlockedIcon height="14" width="14" className="shrink-0" />
        {t("issue.blocked.by")}
      </span>
      {blockers.map((blocker, index) =>
        blocker.id ? (
          <Link
            key={blocker.id}
            href={generateWorkItemLink({
              workspaceSlug: slug,
              projectId: blocker.project_id,
              issueId: blocker.id,
              projectIdentifier: blocker.project_identifier,
              sequenceId: blocker.sequence_id,
            })}
            className="max-w-full truncate text-primary underline-offset-2 hover:underline"
          >
            {`${blocker.project_identifier}-${blocker.sequence_id} ${blocker.name}`}
          </Link>
        ) : (
          // oxlint-disable-next-line react/no-array-index-key -- hidden blockers carry nothing to tell them apart
          <span key={index} className="text-tertiary">
            {t("issue.blocked.hidden")}
          </span>
        )
      )}
    </div>
  );
}
