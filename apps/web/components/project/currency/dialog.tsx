/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useSWRConfig } from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { IProject, TEstimateCurrency } from "@plane/types";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useProject } from "@/hooks/store/use-project";
// local imports
import { CurrencySelectField } from "./select-field";

type Props = {
  workspaceSlug: string;
  project: IProject;
  /** The currency the user already picked elsewhere, waiting to be confirmed. */
  initialCurrency?: TEstimateCurrency;
  onClose: () => void;
};

export const ProjectCurrencyDialog = observer(function ProjectCurrencyDialog(props: Props) {
  const { workspaceSlug, project, initialCurrency, onClose } = props;
  // hooks
  const { t } = useTranslation();
  const { updateProject } = useProject();
  const { getProjectEstimates } = useProjectEstimates();
  const { mutate } = useSWRConfig();
  // states
  const current = project.currency ?? "IRR";
  const [currency, setCurrency] = useState<TEstimateCurrency>(initialCurrency ?? current);
  const [isSaving, setIsSaving] = useState(false);

  const handleSave = async () => {
    setIsSaving(true);
    try {
      await updateProject(workspaceSlug, project.id, { currency });
    } catch {
      setToast({ type: "error", title: t("toast.error"), message: t("project_settings.currency.save_failed") });
      setIsSaving(false);
      return;
    }
    // the cost attributes moved with the project, so what was loaded of them is stale
    void getProjectEstimates(workspaceSlug, project.id);
    void mutate(
      (key) => typeof key === "string" && key.startsWith(`HOME_PROJECT_REPORT_${workspaceSlug}_${project.id}_`)
    );
    setToast({ type: "success", title: t("toast.success"), message: t("project_settings.currency.saved") });
    onClose();
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="md">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t("project_settings.currency.label")}</DialogTitle>
              <DialogDescription>{t("project_settings.currency.description")}</DialogDescription>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-4">
              <CurrencySelectField value={currency} onChange={setCurrency} disabled={isSaving} />
              {currency !== current && (
                <p className="text-body-xs-regular text-warning-primary">
                  {t("project_settings.currency.relabel_warning")}
                </p>
              )}
              <div className="flex justify-end gap-2">
                <Button variant="secondary" size="md" stretch="auto" label={t("cancel")} onClick={onClose} />
                <Button
                  variant="primary"
                  size="md"
                  stretch="auto"
                  label={t("project_settings.currency.save")}
                  loading={isSaving}
                  disabled={isSaving || currency === current}
                  onClick={() => void handleSave()}
                />
              </div>
            </div>
          </DialogBody>
        </DialogMain>
      </DialogContent>
    </Dialog>
  );
});
