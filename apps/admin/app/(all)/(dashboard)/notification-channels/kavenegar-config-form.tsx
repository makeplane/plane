/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { useForm } from "react-hook-form";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import type { IFormattedInstanceConfiguration } from "@plane/types";
import { ControllerInput } from "@/components/common/controller-input";
import { setToast } from "@plane/blocks/toast";
import { useInstance } from "@/hooks/store";
// local imports
import { ChannelConfiguredStatus } from "./channel-configured-status";
import { CheckChannelCredentialsModal } from "./check-channel-credentials-modal";
import { useAdminLanguage } from "@/hooks/use-admin-language";
import type { TAdminMessageKey } from "@/i18n/admin-messages";

type Props = {
  config: IFormattedInstanceConfiguration;
  isConfigured: boolean;
};

type KavenegarFormValues = Record<"KAVENEGAR_API_KEY" | "KAVENEGAR_SENDER_LINE", string>;

const kavenegarFields: {
  name: keyof KavenegarFormValues;
  labelKey: TAdminMessageKey;
  /** A dictionary key, or a literal example value. */
  placeholder: TAdminMessageKey | (string & {});
  type: "text" | "password";
  descriptionKey: TAdminMessageKey;
  required: boolean;
}[] = [
  {
    name: "KAVENEGAR_API_KEY",
    labelKey: "sms_provider.api_key",
    placeholder: "sms_provider.api_key_placeholder",
    type: "password",
    descriptionKey: "sms_provider.api_key_hint",
    required: true,
  },
  {
    name: "KAVENEGAR_SENDER_LINE",
    labelKey: "sms_provider.sender",
    placeholder: "20006535",
    type: "text",
    descriptionKey: "sms_provider.sender_hint",
    required: true,
  },
];

/**
 * Instance level Kavenegar SMS settings.
 */
export function InstanceKavenegarConfigForm(props: Props) {
  const { config, isConfigured } = props;
  const { t } = useAdminLanguage();

  const { updateInstanceConfigurations, fetchInstanceInfo } = useInstance();
  const [isCheckModalOpen, setIsCheckModalOpen] = useState(false);

  const {
    handleSubmit,
    control,
    formState: { errors, isSubmitting },
  } = useForm<KavenegarFormValues>({
    defaultValues: {
      KAVENEGAR_API_KEY: config.KAVENEGAR_API_KEY ?? "",
      KAVENEGAR_SENDER_LINE: config.KAVENEGAR_SENDER_LINE ?? "",
    },
  });

  const onSubmit = async (formData: KavenegarFormValues) => {
    await updateInstanceConfigurations({
      KAVENEGAR_API_KEY: formData.KAVENEGAR_API_KEY,
      KAVENEGAR_SENDER_LINE: formData.KAVENEGAR_SENDER_LINE,
    })
      .then(() => fetchInstanceInfo())
      .then(() =>
        setToast({
          type: "success",
          title: t("common.success"),
          message: t("sms_provider.saved"),
        })
      )
      .catch((err) => {
        console.error(err);
        setToast({
          type: "error",
          title: t("sms_provider.not_saved"),
          message: typeof err?.error === "string" ? err.error : t("sms_provider.save_failed"),
        });
      });
  };

  return (
    <div className="border-b border-subtle pb-8">
      <div className="flex items-start justify-between gap-4 pb-6">
        <div className="space-y-1">
          <h3 className="text-13 font-medium text-primary">{t("sms_provider.name")}</h3>
          <p className="text-11 font-regular text-tertiary">
            {t("sms_provider.description")}
            <a
              href="https://kavenegar.com/docs"
              target="_blank"
              rel="noreferrer"
              className="ml-1 text-accent-primary hover:underline"
            >
              {t("common.docs")}
            </a>
          </p>
        </div>
        <ChannelConfiguredStatus isConfigured={isConfigured} />
      </div>

      <form onSubmit={handleSubmit(onSubmit)}>
        <div className="grid-col grid w-full max-w-4xl grid-cols-1 items-start justify-between gap-10 lg:grid-cols-2">
          {kavenegarFields.map((field) => (
            <ControllerInput<KavenegarFormValues>
              key={field.name}
              name={field.name}
              control={control}
              type={field.type}
              label={t(field.labelKey)}
              placeholder={
                field.placeholder.startsWith("sms_provider.")
                  ? t(field.placeholder as TAdminMessageKey)
                  : field.placeholder
              }
              description={t(field.descriptionKey)}
              error={Boolean(errors[field.name])}
              required={field.required}
            />
          ))}
        </div>

        <div className="flex max-w-4xl items-center gap-4 py-1 pt-8">
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            type="submit"
            loading={isSubmitting}
            disabled={isSubmitting}
            tabIndex={0}
            label={t("common.save_changes")}
          />
          <Button
            variant="tertiary"
            size="md"
            stretch="auto"
            onClick={() => setIsCheckModalOpen(true)}
            tabIndex={0}
            label={t("notify.check")}
          />
        </div>
      </form>

      <CheckChannelCredentialsModal
        channel="SMS"
        channelName={t("sms_provider.name")}
        isOpen={isCheckModalOpen}
        handleClose={() => setIsCheckModalOpen(false)}
      />
    </div>
  );
}
