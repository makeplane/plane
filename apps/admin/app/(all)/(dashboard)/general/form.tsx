/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { Select, SelectContent, SelectItem, SelectList, SelectTrigger } from "@makeplane/propel/components/select";
import { FALLBACK_LANGUAGE, SUPPORTED_LANGUAGES } from "@plane/i18n";
import type { IInstance, IInstanceAdmin } from "@plane/types";
// components
import { ControllerInput } from "@/components/common/controller-input";
import { setToast } from "@plane/blocks/toast";
// hooks
import { useInstance } from "@/hooks/store";
import { useAdminLanguage } from "@/hooks/use-admin-language";

export interface IGeneralConfigurationForm {
  instance: IInstance;
  instanceAdmins: IInstanceAdmin[];
  defaultLanguage: string | undefined;
}

type TGeneralFormValues = {
  instance_name: string | undefined;
  DEFAULT_LANGUAGE: string;
};

const LANGUAGE_OPTIONS = Object.fromEntries(SUPPORTED_LANGUAGES.map(({ value, label }) => [value, label]));

export const GeneralConfigurationForm = observer(function GeneralConfigurationForm(props: IGeneralConfigurationForm) {
  const { instance, instanceAdmins, defaultLanguage } = props;
  const languageLabelId = useId();
  // hooks
  const { updateInstanceInfo, updateInstanceConfigurations } = useInstance();
  const { t } = useAdminLanguage();

  // form data
  const {
    handleSubmit,
    control,
    reset,
    formState: { errors, isDirty, isSubmitting, dirtyFields },
  } = useForm<TGeneralFormValues>({
    defaultValues: {
      instance_name: instance?.instance_name,
      DEFAULT_LANGUAGE: defaultLanguage || FALLBACK_LANGUAGE,
    },
  });

  const onSubmit = async (formData: TGeneralFormValues) => {
    const payload: Partial<IInstance> = { instance_name: formData.instance_name };

    try {
      if (dirtyFields.instance_name) await updateInstanceInfo(payload);
      if (dirtyFields.DEFAULT_LANGUAGE)
        await updateInstanceConfigurations({ DEFAULT_LANGUAGE: formData.DEFAULT_LANGUAGE });
      // the saved values become the new baseline, so Save disables again until the next edit
      reset(formData);
      setToast({
        type: "success",
        title: t("common.success"),
        message: t("general.saved"),
      });
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="space-y-8">
      <div className="space-y-4">
        <div className="text-body-md-medium text-primary">{t("general.details")}</div>
        <div className="grid-col grid w-full grid-cols-1 items-center justify-between gap-8 md:grid-cols-2 lg:grid-cols-3">
          <ControllerInput
            key="instance_name"
            name="instance_name"
            control={control}
            type="text"
            label={t("general.name")}
            placeholder={t("general.name_placeholder")}
            error={Boolean(errors.instance_name)}
            required
          />

          <InputField
            id="email"
            name="email"
            type="email"
            size="lg"
            orientation="vertical"
            label={t("general.email")}
            value={instanceAdmins[0]?.user_detail?.email ?? ""}
            placeholder={t("general.email_placeholder")}
            autoComplete="on"
            disabled
          />

          <InputField
            id="instance_id"
            name="instance_id"
            type="text"
            size="lg"
            orientation="vertical"
            label={t("general.instance_id")}
            value={instance.instance_id}
            disabled
          />

          <div className="flex flex-col gap-1">
            <span id={languageLabelId} className="text-body-xs-medium text-primary">
              {t("general.default_language")}
            </span>
            <Controller
              control={control}
              name="DEFAULT_LANGUAGE"
              render={({ field: { value, onChange } }) => (
                <Select items={LANGUAGE_OPTIONS} value={value} onValueChange={(next) => onChange(next)}>
                  <SelectTrigger variant="secondary" size="lg" aria-labelledby={languageLabelId} />
                  <SelectContent>
                    <SelectList>
                      {SUPPORTED_LANGUAGES.map((language) => (
                        <SelectItem key={language.value} value={language.value} label={language.label} size="lg" />
                      ))}
                    </SelectList>
                  </SelectContent>
                </Select>
              )}
            />
            <span className="text-caption-sm-regular text-tertiary">{t("general.default_language_hint")}</span>
          </div>
        </div>
      </div>

      <div>
        <Button
          variant="primary"
          size="md"
          stretch="auto"
          onClick={() => {
            void handleSubmit(onSubmit)();
          }}
          loading={isSubmitting}
          disabled={!isDirty}
          label={t(isSubmitting ? "common.saving" : "common.save_changes")}
        />
      </div>
    </div>
  );
});
