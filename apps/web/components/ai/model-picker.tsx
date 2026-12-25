/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TAIChatModel } from "@plane/types";

type TProps = {
  models: TAIChatModel[];
  value: string | undefined;
  onChange: (model: string) => void;
};

/** Which model answers. Shown even with a single model, so that people see which one it is. */
export function AIModelPicker({ models, value, onChange }: TProps) {
  const { t } = useTranslation();
  if (models.length === 0) return null;
  return (
    <label className="flex min-w-0 items-center gap-1.5 text-body-xs-regular text-tertiary">
      <span className="shrink-0">{t("assistant.model.label")}</span>
      <select
        className="min-w-0 rounded-md border border-subtle bg-surface-1 px-1.5 py-1 text-body-xs-medium text-secondary"
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => event.stopPropagation()}
      >
        <option value="">{t("assistant.model.auto")}</option>
        {models.map((model) => {
          const abilities = [
            model.supports_vision && t("assistant.model.vision"),
            model.supports_video && t("assistant.model.video"),
            model.supports_documents && t("assistant.model.documents"),
          ].filter(Boolean);
          return (
            <option key={model.id} value={model.id}>
              {abilities.length ? `${model.label} (${abilities.join(", ")})` : model.label}
            </option>
          );
        })}
      </select>
    </label>
  );
}
