/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cn } from "@plane/utils";
import { getHealthOption, PORTFOLIO_STATE_OPTIONS, PROJECT_STATE_OPTIONS, PRIORITY_OPTIONS } from "./constants";
import type { TPortfolioState, TProjectHealth, TProjectPlanningState, TProjectPriority } from "./types";

type TBadgeProps = { dot: string; text: string; label: string; className?: string };

/** Colour dot + text label: status is never conveyed by colour alone. */
export function Badge({ dot, text, label, className }: TBadgeProps) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-11 whitespace-nowrap", text, className)}>
      <span aria-hidden className={cn("size-2 flex-shrink-0 rounded-full", dot)} />
      {label}
    </span>
  );
}

export function PortfolioStateBadge({ state }: { state: TPortfolioState }) {
  const o = PORTFOLIO_STATE_OPTIONS.find((s) => s.value === state);
  return o ? <Badge {...o} /> : null;
}

export function ProjectStateBadge({ state }: { state: TProjectPlanningState }) {
  const o = PROJECT_STATE_OPTIONS.find((s) => s.value === state);
  return o ? <Badge {...o} /> : null;
}

export function PriorityBadge({ priority }: { priority: TProjectPriority }) {
  const o = PRIORITY_OPTIONS.find((s) => s.value === priority);
  return o ? <Badge {...o} /> : null;
}

export function HealthBadge({ health }: { health: TProjectHealth | null }) {
  return <Badge {...getHealthOption(health)} />;
}
