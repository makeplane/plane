/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useForm } from "react-hook-form";
import { Button } from "@makeplane/propel/components/button";
import type { IFormattedInstanceConfiguration, TInstanceAIConfigurationKeys } from "@plane/types";
// components
import type { TControllerInputFormField } from "@/components/common/controller-input";
import { ControllerInput } from "@/components/common/controller-input";
import { setToast } from "@plane/blocks/toast";
// hooks
import { useInstance } from "@/hooks/store";
import { useAdminLanguage } from "@/hooks/use-admin-language";
import { RichMessage } from "@/components/common/rich-message";

type IInstanceAIForm = {
  config: IFormattedInstanceConfiguration;
};

type AIFormValues = Record<TInstanceAIConfigurationKeys, string>;

export function InstanceAIForm(props: IInstanceAIForm) {
  const { config } = props;
  // store
  const { updateInstanceConfigurations } = useInstance();
  const { t } = useAdminLanguage();
  // form data
  const {
    handleSubmit,
    control,
    formState: { errors, isSubmitting },
  } = useForm<AIFormValues>({
    defaultValues: {
      LLM_API_KEY: config["LLM_API_KEY"],
      LLM_MODEL: config["LLM_MODEL"],
    },
  });

  const aiFormFields: TControllerInputFormField<AIFormValues>[] = [
    {
      key: "LLM_MODEL",
      type: "text",
      label: t("ai.model"),
      description: (
        <RichMessage
          template={t("ai.model_hint")}
          parts={{
            link: (
              <a
                href="https://platform.openai.com/docs/models/overview"
                target="_blank"
                className="text-accent-primary hover:underline"
                rel="noreferrer"
                aria-label={t("ai.models_aria")}
              >
                {t("common.learn_more")}
              </a>
            ),
          }}
        />
      ),
      placeholder: "gpt-4o-mini",
      error: Boolean(errors.LLM_MODEL),
      required: false,
    },
    {
      key: "LLM_API_KEY",
      type: "password",
      label: t("ai.api_key"),
      description: (
        <RichMessage
          template={t("ai.api_key_hint")}
          parts={{
            link: (
              <a
                href="https://platform.openai.com/api-keys"
                target="_blank"
                className="text-accent-primary hover:underline"
                rel="noreferrer"
                aria-label={t("ai.keys_aria")}
              >
                {t("common.here")}
              </a>
            ),
          }}
        />
      ),
      placeholder: "sk-asddassdfasdefqsdfasd23das3dasdcasd",
      error: Boolean(errors.LLM_API_KEY),
      required: false,
    },
  ];

  const onSubmit = async (formData: AIFormValues) => {
    const payload: Partial<AIFormValues> = { ...formData };

    await updateInstanceConfigurations(payload)
      .then(() =>
        setToast({
          type: "success",
          title: t("common.success"),
          message: t("ai.saved"),
        })
      )
      .catch((err) => console.error(err));
  };

  return (
    <div className="space-y-8">
      <div className="space-y-3">
        <div>
          <div className="pb-1 text-h6-medium text-primary">OpenAI</div>
          <div className="text-body-sm-regular text-tertiary">{t("ai.openai_hint")}</div>
        </div>
        <div className="grid-col grid w-full grid-cols-1 items-center justify-between gap-x-12 gap-y-8 lg:grid-cols-3">
          {aiFormFields.map((field) => (
            <ControllerInput
              key={field.key}
              control={control}
              type={field.type}
              name={field.key}
              label={field.label}
              description={field.description}
              placeholder={field.placeholder}
              error={field.error}
              required={field.required}
            />
          ))}
        </div>
      </div>

      <div className="flex flex-col items-start gap-4">
        <Button
          variant="primary"
          size="md"
          stretch="auto"
          onClick={handleSubmit(onSubmit)}
          loading={isSubmitting}
          label={t(isSubmitting ? "common.saving" : "common.save_changes")}
        />
      </div>
    </div>
  );
}
