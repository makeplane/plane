/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { createContext, useContext } from "react";
import type { TGroupedIssues, TSubGroupedIssues } from "@plane/types";
// hooks
import type { TSelectionHelper } from "@/hooks/use-multiple-select";

/** la selección de varios tickets llega a cada tarjeta del tablero sin pasarla por todas las columnas */
export const KanbanSelectionContext = createContext<TSelectionHelper | undefined>(undefined);

export const useKanbanSelection = () => useContext(KanbanSelectionContext);

/** en el tablero con filas, cada celda (columna y fila) es un grupo aparte para elegir de a varios */
export const getKanbanSelectionGroupId = (groupId: string, subGroupId: string | undefined) =>
  subGroupId && subGroupId !== "null" ? `${groupId}__${subGroupId}` : groupId;

/** los tickets de cada columna, o de cada celda si el tablero tiene filas, en el orden en que se ven */
export const getKanbanSelectionEntities = (
  groupedIssueIds: TGroupedIssues | TSubGroupedIssues,
  hasSubGroups: boolean
): Record<string, string[]> => {
  if (!hasSubGroups) return { ...(groupedIssueIds as TGroupedIssues) };
  const entities: Record<string, string[]> = {};
  for (const [groupId, subGroups] of Object.entries(groupedIssueIds as TSubGroupedIssues)) {
    for (const [subGroupId, issueIds] of Object.entries(subGroups ?? {})) {
      entities[getKanbanSelectionGroupId(groupId, subGroupId)] = issueIds ?? [];
    }
  }
  return entities;
};
