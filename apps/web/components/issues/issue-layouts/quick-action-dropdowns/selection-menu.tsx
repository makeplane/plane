/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { createContext, useContext, useMemo } from "react";
import { observer } from "mobx-react";
// hooks
import type { TSelectionHelper } from "@/hooks/use-multiple-select";

export type TIssueSelectionMenu = {
  isSelected: boolean;
  toggle: () => void;
};

/**
 * la tarjeta o fila que se puede elegir de a varios se lo dice a su menú (el de "⋯" y el del clic derecho),
 * así aparece la opción "seleccionar" sin pasarla por todas las capas
 */
const IssueSelectionMenuContext = createContext<TIssueSelectionMenu | undefined>(undefined);

export const useIssueSelectionMenu = () => useContext(IssueSelectionMenuContext);

type Props = {
  canSelect: boolean;
  children: React.ReactNode;
  groupId: string;
  issueId: string;
  selectionHelpers: TSelectionHelper | undefined;
};

// con esto aparece la opción seleccionar en el clic derecho de la tarjeta o la fila
export const IssueSelectionMenuProvider = observer(function IssueSelectionMenuProvider(props: Props) {
  const { canSelect, children, groupId, issueId, selectionHelpers } = props;
  const isSelected = !!selectionHelpers?.getIsEntitySelected(issueId);

  const value = useMemo(
    () =>
      canSelect && selectionHelpers
        ? {
            isSelected,
            // desde el menú no hay tecla shift: elige solo este ticket
            toggle: () => selectionHelpers.handleEntityClick({ shiftKey: false } as React.MouseEvent, issueId, groupId),
          }
        : undefined,
    [canSelect, groupId, isSelected, issueId, selectionHelpers]
  );

  return <IssueSelectionMenuContext.Provider value={value}>{children}</IssueSelectionMenuContext.Provider>;
});
