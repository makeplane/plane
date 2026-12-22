/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React, { useState } from "react";
import type { Control, FieldPath, FieldValues } from "react-hook-form";
import { Controller } from "react-hook-form";
// icons
import { HideOutline, ShowOutline } from "@makeplane/propel/icons";
// plane internal packages
import { InputField } from "@makeplane/propel/components/input-field";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { useAdminLanguage } from "@/hooks/use-admin-language";

// Generic over the form's values because react-hook-form's Control is invariant: its
// `_options.validate` narrows `name` to a keyof union, so `Control<any>` no longer
// accepts a typed form's control. Inferring from `control` keeps call sites unchanged.
type Props<TFieldValues extends FieldValues = FieldValues> = {
  control: Control<TFieldValues>;
  type: "text" | "password";
  name: FieldPath<TFieldValues>;
  label: string;
  description?: string | React.ReactNode;
  placeholder: string;
  error: boolean;
  required: boolean;
};

export type TControllerInputFormField<TFieldValues extends FieldValues = FieldValues> = {
  key: FieldPath<TFieldValues>;
  type: "text" | "password";
  label: string;
  description?: string | React.ReactNode;
  placeholder: string;
  error: boolean;
  required: boolean;
};

export function ControllerInput<TFieldValues extends FieldValues = FieldValues>(props: Props<TFieldValues>) {
  const { name, control, type, label, description, placeholder, error, required } = props;
  // states
  const [showPassword, setShowPassword] = useState(false);
  const { t } = useAdminLanguage();

  return (
    <Controller
      control={control}
      name={name}
      rules={{ required: required ? t("common.required_field", { field: label }) : false }}
      render={({ field: { value, onChange, ref }, fieldState }) => (
        <InputField
          size="lg"
          orientation="vertical"
          id={name}
          name={name}
          // keys, hosts and addresses are Latin even on a right-to-left page
          dir="auto"
          type={type === "password" && showPassword ? "text" : type}
          label={label}
          required={required}
          value={value ?? ""}
          onChange={onChange}
          ref={ref}
          error={error ? (fieldState.error?.message ?? t("common.invalid_field", { field: label })) : undefined}
          hint={description}
          placeholder={placeholder}
          endIcon={
            type === "password" ? (
              <IconButton
                variant="ghost"
                size="sm"
                aria-label={t(showPassword ? "common.hide_password" : "common.show_password")}
                aria-pressed={showPassword}
                icon={<Icon icon={showPassword ? HideOutline : ShowOutline} />}
                onClick={() => setShowPassword((visible) => !visible)}
              />
            ) : undefined
          }
        />
      )}
    />
  );
}
