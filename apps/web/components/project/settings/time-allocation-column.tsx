/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
// hooks
import { useMember } from "@/hooks/store/use-member";
// local imports
import type { RowData } from "@/components/projects/settings/useProjectColumns";
import { TIME_ALLOCATION_OPTIONS } from "./time-allocation";

type Props = {
  rowData: RowData;
  projectId: string;
  workspaceSlug: string;
  isAdmin: boolean;
};

/** The share of a member's time planned on this project. Only project admins can change it. */
export const TimeAllocationColumn = observer(function TimeAllocationColumn(props: Props) {
  const { rowData, projectId, workspaceSlug, isAdmin } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const {
    project: { updateMemberTimeAllocation },
  } = useMember();
  // derived values
  const savedValue = rowData.time_allocation_percent ?? null;

  if (!isAdmin) {
    return <div className="text-secondary">{savedValue === null ? "—" : `${savedValue}%`}</div>;
  }

  const handleChange = async (raw: string) => {
    const next = raw === "" ? null : Number(raw);
    try {
      await updateMemberTimeAllocation(workspaceSlug, projectId, rowData.member.id, next);
    } catch (err) {
      setToast({
        type: "error",
        title: t("time_allocation.save_failed"),
        message: (err as { error?: string } | undefined)?.error,
      });
    }
  };

  return (
    <select
      aria-label={t("time_allocation.column")}
      // controlled by the saved value: a refused write leaves the select showing what is stored
      value={savedValue === null ? "" : String(savedValue)}
      onChange={(event) => void handleChange(event.target.value)}
      className="w-20 rounded-md border border-subtle bg-layer-1 px-2 py-1 text-body-xs-regular text-primary"
    >
      <option value="">—</option>
      {TIME_ALLOCATION_OPTIONS.map((option) => (
        <option key={option} value={String(option)}>
          {option}%
        </option>
      ))}
    </select>
  );
});
