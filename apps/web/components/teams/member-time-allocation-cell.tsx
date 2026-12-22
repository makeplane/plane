/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Popover, PopoverBody, PopoverContent, PopoverTrigger } from "@makeplane/propel/components/popover";
import { useTranslation } from "@plane/i18n";
// services
import type { TMemberTimeAllocation } from "@/services/member-time-allocation.service";
// local imports
import { getTimeAllocationBand, TIME_ALLOCATION_BAND_STYLE } from "./time-allocation-band";

type Props = {
  allocation: TMemberTimeAllocation | undefined;
};

/**
 * The member's total planned time as a coloured chip. Clicking it lists the share on each project.
 * The list opens in a popover, so the table's scroll container does not clip it.
 */
export function MemberTimeAllocationCell({ allocation }: Props) {
  // plane hooks
  const { t } = useTranslation();

  if (!allocation) return <span className="text-secondary">—</span>;

  const style = TIME_ALLOCATION_BAND_STYLE[getTimeAllocationBand(allocation.total)];

  return (
    <Popover>
      <PopoverTrigger
        render={<button type="button" className="rounded-full px-2.5 py-0.5 text-body-xs-semibold" style={style} />}
      >
        {allocation.total}%
      </PopoverTrigger>
      {/* Focus stays on the chip: moving it into the panel scrolls the Teams shell sideways. */}
      <PopoverContent variant="rich" side="bottom" align="start" sideOffset={6} initialFocus={false}>
        <PopoverBody>
          <div className="mb-1 text-body-xs-semibold text-primary">{t("time_allocation.by_project")}</div>
          <ul className="flex flex-col gap-1">
            {allocation.projects.map((project) => (
              <li
                key={project.project_id}
                className="flex items-center justify-between gap-3 text-body-xs-regular text-secondary"
              >
                <span className="truncate">{project.project_name}</span>
                <span>{project.percent}%</span>
              </li>
            ))}
          </ul>
          <div className="mt-2 flex items-center justify-between border-t border-subtle pt-1 text-body-xs-semibold text-primary">
            <span>{t("time_allocation.total")}</span>
            <span>{allocation.total}%</span>
          </div>
        </PopoverBody>
      </PopoverContent>
    </Popover>
  );
}
