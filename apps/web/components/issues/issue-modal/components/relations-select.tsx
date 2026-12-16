/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { Pill } from "@makeplane/propel/elements/pill";
import { CloseOutline, RelatesToOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TIssueRelationTypes } from "@plane/types";
import { ExistingIssuesListModal } from "@/components/core/modals/existing-issues-list-modal";
import { useTimeLineRelationOptions } from "@/components/relations";
import { addPendingIssueRelations } from "../relations";
import type { TPendingIssueRelation } from "../relations";

type Props = {
  workspaceSlug: string;
  projectId: string;
  value: TPendingIssueRelation[];
  onChange: (value: TPendingIssueRelation[]) => void;
  disabled?: boolean;
};

export function IssueRelationsSelect({ workspaceSlug, projectId, value, onChange, disabled }: Props) {
  const { t } = useTranslation();
  const options = useTimeLineRelationOptions();
  const [relationType, setRelationType] = useState<TIssueRelationTypes | null>(null);

  return (
    <>
      <Menu>
        <MenuTrigger disabled={disabled} render={<Pill size="sm" variant="outline" />}>
          <RelatesToOutline className="size-3.5" />
          {t("common.relations")}
        </MenuTrigger>
        <MenuContent side="bottom" align="start">
          {Object.values(options).map((option) => (
            <MenuItem
              key={option.key}
              icon={option.icon(12)}
              label={t(option.i18n_label)}
              onClick={() => setRelationType(option.key)}
            />
          ))}
        </MenuContent>
      </Menu>
      {value.map(({ relationType: type, issue }) => (
        <span
          key={issue.id}
          className="inline-flex items-center gap-1 rounded-sm bg-layer-1 px-2 py-1 text-body-xs-regular"
        >
          <span title={issue.name} className="inline-flex items-center gap-1">
            {options[type].icon(12)}
            {t(options[type].i18n_label)}: {issue.project__identifier}-{issue.sequence_id}
          </span>
          <button
            type="button"
            disabled={disabled}
            aria-label={`${t("common.remove")} ${t(options[type].i18n_label)}: ${issue.project__identifier}-${issue.sequence_id}`}
            onClick={() => onChange(value.filter((relation) => relation.issue.id !== issue.id))}
          >
            <CloseOutline className="size-3" />
          </button>
        </span>
      ))}
      {relationType && (
        <ExistingIssuesListModal
          key={`${projectId}-${relationType}`}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          isOpen
          handleClose={() => setRelationType(null)}
          searchParams={{ issue_relation: true }}
          workspaceLevelToggle
          shouldHideIssue={(issue) => value.some((relation) => relation.issue.id === issue.id)}
          handleOnSubmit={async (issues) => {
            onChange(addPendingIssueRelations(value, relationType, issues));
          }}
        />
      )}
    </>
  );
}
