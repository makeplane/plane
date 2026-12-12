/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import type { IProject, TEstimateCurrency } from "@plane/types";
// local imports
import { ProjectCurrencyDialog } from "./dialog";
import { CurrencySelectField } from "./select-field";

type Props = {
  workspaceSlug: string;
  project: IProject;
  disabled?: boolean;
};

/** The project's currency in its settings. A pick is only saved once the dialog is confirmed. */
export const ProjectCurrencyField = observer(function ProjectCurrencyField(props: Props) {
  const { workspaceSlug, project, disabled } = props;
  const [picked, setPicked] = useState<TEstimateCurrency | null>(null);
  const current = project.currency ?? "IRR";

  return (
    <>
      <CurrencySelectField
        value={current}
        disabled={disabled}
        onChange={(currency) => {
          if (currency !== current) setPicked(currency);
        }}
      />
      {picked && (
        <ProjectCurrencyDialog
          workspaceSlug={workspaceSlug}
          project={project}
          initialCurrency={picked}
          onClose={() => setPicked(null)}
        />
      )}
    </>
  );
});
