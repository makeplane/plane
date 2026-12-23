/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useState } from "react";
import { useForm } from "react-hook-form";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import type { IBaleWebhookState, IFormattedInstanceConfiguration } from "@plane/types";
import { ControllerInput } from "@/components/common/controller-input";
import { setToast } from "@plane/blocks/toast";
import { useInstance } from "@/hooks/store";
// local imports
import { BaleWebhookModal } from "./bale-webhook-modal";
import type { TBaleWebhookAction } from "./bale-webhook-modal";
import { ChannelConfiguredStatus } from "./channel-configured-status";
import { CheckChannelCredentialsModal } from "./check-channel-credentials-modal";
import { generateWebhookSecret, WebhookSecretField } from "./webhook-secret-field";
import { useAdminLanguage } from "@/hooks/use-admin-language";

type Props = {
  config: IFormattedInstanceConfiguration;
  isConfigured: boolean;
};

type BaleFormValues = Record<
  "BALE_BOT_TOKEN" | "BALE_BOT_USERNAME" | "BALE_WEBHOOK_BASE_URL" | "BALE_WEBHOOK_SECRET",
  string
>;

/**
 * Instance level Bale bot settings.
 * One bot is shared by every member of the instance: members link their own Bale chat from their
 * profile notification settings with a one time pairing code, never by entering a chat id here.
 */
export function InstanceBaleConfigForm(props: Props) {
  const { config, isConfigured } = props;
  const { t } = useAdminLanguage();

  const { updateInstanceConfigurations, fetchInstanceInfo } = useInstance();
  const [isCheckModalOpen, setIsCheckModalOpen] = useState(false);
  const [webhookAction, setWebhookAction] = useState<TBaleWebhookAction | null>(null);
  const [isWebhookPending, setIsWebhookPending] = useState(false);

  const {
    handleSubmit,
    control,
    getValues,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<BaleFormValues>({
    defaultValues: {
      BALE_BOT_TOKEN: config.BALE_BOT_TOKEN ?? "",
      BALE_BOT_USERNAME: config.BALE_BOT_USERNAME ?? "",
      BALE_WEBHOOK_BASE_URL: config.BALE_WEBHOOK_BASE_URL ?? "",
      BALE_WEBHOOK_SECRET: config.BALE_WEBHOOK_SECRET ?? "",
    },
  });

  const isBusy = isSubmitting || isWebhookPending;

  const onSubmit = async (formData: BaleFormValues) => {
    await updateInstanceConfigurations({
      BALE_BOT_TOKEN: formData.BALE_BOT_TOKEN,
      BALE_BOT_USERNAME: formData.BALE_BOT_USERNAME,
      BALE_WEBHOOK_BASE_URL: formData.BALE_WEBHOOK_BASE_URL,
      BALE_WEBHOOK_SECRET: formData.BALE_WEBHOOK_SECRET,
    })
      .then(() => fetchInstanceInfo())
      .then(() =>
        setToast({
          type: "success",
          title: t("common.success"),
          message: t("bale.saved"),
        })
      )
      .catch((err) => {
        console.error(err);
        setToast({
          type: "error",
          title: t("bale.not_saved"),
          message: typeof err?.error === "string" ? err.error : t("bale.save_failed"),
        });
      });
  };

  const handleGenerateSecret = () => {
    setValue("BALE_WEBHOOK_SECRET", generateWebhookSecret());
    setToast({
      type: "info",
      title: t("bale.secret_generated"),
      message: t("bale.secret_generated_body"),
    });
  };

  // the backend reads the bot username from Bale itself, so adopt it when the field was left empty
  const handleRegistered = useCallback(
    (state: IBaleWebhookState) => {
      if (!state.bot_username) return;
      if (getValues("BALE_BOT_USERNAME")) return;
      setValue("BALE_BOT_USERNAME", state.bot_username, { shouldDirty: true });
      setToast({
        type: "info",
        title: t("bale.username_filled"),
        message: t("bale.username_filled_body"),
      });
    },
    [getValues, setValue, t]
  );

  // register needs a bot token, warn instead of sending a request the API is bound to reject
  const openWebhookModal = (action: TBaleWebhookAction) => {
    if (action === "REGISTER" && !isConfigured) {
      setToast({ type: "warning", title: t("bale.token_missing"), message: t("bale.token_missing_body") });
      return;
    }
    setWebhookAction(action);
  };

  return (
    <div className="border-b border-subtle pb-8">
      <div className="flex items-start justify-between gap-4 pb-6">
        <div className="space-y-1">
          <h3 className="text-13 font-medium text-primary">{t("bale.name")}</h3>
          <p className="text-11 font-regular text-tertiary">
            {t("bale.description")}
            <a
              href="https://docs.bale.ai/"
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
          <ControllerInput<BaleFormValues>
            name="BALE_BOT_TOKEN"
            control={control}
            type="password"
            label={t("bale.token")}
            placeholder="1234567890:AAExxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
            description={t("bale.token_hint")}
            error={Boolean(errors.BALE_BOT_TOKEN)}
            required
          />
          <ControllerInput<BaleFormValues>
            name="BALE_BOT_USERNAME"
            control={control}
            type="text"
            label={t("bale.username")}
            placeholder="@my_plane_bot"
            description={t("bale.username_hint")}
            error={Boolean(errors.BALE_BOT_USERNAME)}
            required={false}
          />
        </div>

        <div className="w-full max-w-4xl pt-6">
          <ControllerInput<BaleFormValues>
            name="BALE_WEBHOOK_BASE_URL"
            control={control}
            type="text"
            label={t("bale.base_url")}
            placeholder="https://plane.example.com"
            description={t("bale.base_url_hint")}
            error={Boolean(errors.BALE_WEBHOOK_BASE_URL)}
            required={false}
          />
        </div>

        <div className="w-full max-w-4xl pt-6">
          <WebhookSecretField<BaleFormValues>
            control={control}
            name="BALE_WEBHOOK_SECRET"
            label={t("bale.secret")}
            placeholder={t("bale.secret_placeholder")}
            description={t("bale.secret_hint")}
            error={Boolean(errors.BALE_WEBHOOK_SECRET)}
            isSecretConfigured={Boolean(config.BALE_WEBHOOK_SECRET)}
            isGenerateDisabled={isBusy}
            onGenerate={handleGenerateSecret}
          />
        </div>

        <div className="flex max-w-4xl flex-wrap items-center gap-4 py-1 pt-8">
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            type="submit"
            loading={isSubmitting}
            disabled={isBusy}
            tabIndex={0}
            label={t("common.save_changes")}
          />
          <Button
            variant="tertiary"
            size="md"
            stretch="auto"
            type="button"
            onClick={() => setIsCheckModalOpen(true)}
            disabled={isBusy}
            tabIndex={0}
            label={t("notify.check")}
          />
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            type="button"
            onClick={() => openWebhookModal("REGISTER")}
            disabled={isBusy}
            tabIndex={0}
            label={t("bale.register_webhook")}
          />
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            type="button"
            onClick={() => openWebhookModal("STATUS")}
            disabled={isBusy}
            tabIndex={0}
            label={t("bale.webhook_status")}
          />
          <Button
            variant="danger-outline"
            size="md"
            stretch="auto"
            type="button"
            onClick={() => openWebhookModal("UNREGISTER")}
            disabled={isBusy}
            tabIndex={0}
            label={t("bale.delete_webhook")}
          />
        </div>
      </form>

      <CheckChannelCredentialsModal
        channel="BALE"
        channelName={t("bale.name")}
        isOpen={isCheckModalOpen}
        handleClose={() => setIsCheckModalOpen(false)}
      />

      <BaleWebhookModal
        action={webhookAction ?? "STATUS"}
        isOpen={webhookAction !== null}
        isBotTokenConfigured={isConfigured}
        handleClose={() => setWebhookAction(null)}
        onPendingChange={setIsWebhookPending}
        onRegistered={handleRegistered}
      />
    </div>
  );
}
