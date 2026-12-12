/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { SelectField } from "@makeplane/propel/components/select-field";
// plane imports
import { ESTIMATE_CURRENCIES } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TEstimateCurrency } from "@plane/types";

type Props = {
  value: TEstimateCurrency;
  onChange: (currency: TEstimateCurrency) => void;
  disabled?: boolean;
};

export function CurrencySelectField(props: Props) {
  const { value, onChange, disabled } = props;
  const { t } = useTranslation();
  const label = (code: TEstimateCurrency) => t(`project_settings.estimates.currencies.${code}`);

  return (
    <SelectField<TEstimateCurrency>
      label={t("project_settings.currency.label")}
      size="lg"
      value={value}
      disabled={disabled}
      onValueChange={(next) => {
        if (next) onChange(next);
      }}
      options={ESTIMATE_CURRENCIES.map((code) => ({ value: code, label: label(code) }))}
      itemToStringLabel={label}
    />
  );
}
