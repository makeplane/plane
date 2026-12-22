/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import type { MouseEvent as ReactMouseEvent } from "react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { InstanceService } from "@plane/services";
import type { IBaleWebhookState } from "@plane/types";
import { cn } from "@plane/utils";
import { useAdminLanguage } from "@/hooks/use-admin-language";

export type TBaleWebhookAction = "REGISTER" | "STATUS" | "UNREGISTER";

type Props = {
  action: TBaleWebhookAction;
  isOpen: boolean;
  isBotTokenConfigured: boolean;
  handleClose: () => void;
  onPendingChange?: (isPending: boolean) => void;
  onRegistered?: (state: IBaleWebhookState) => void;
};

enum EBaleWebhookSteps {
  CONFIRM = "CONFIRM",
  SUCCESS = "SUCCESS",
  FAILED = "FAILED",
}

const ACTION_COPY = {
  REGISTER: {
    title: "bale.register_title",
    runningLabel: "bale.registering",
    actionLabel: "bale.register_webhook",
    successTitle: "bale.registered_title",
    successBody: "bale.registered_body",
    failureTitle: "bale.register_failed",
  },
  STATUS: {
    title: "bale.status_title",
    runningLabel: "bale.checking_status",
    actionLabel: "bale.check_status",
    successTitle: "bale.webhook_status",
    successBody: "bale.status_body",
    failureTitle: "bale.status_failed",
  },
  UNREGISTER: {
    title: "bale.delete_title",
    runningLabel: "bale.deleting",
    actionLabel: "bale.delete_webhook",
    successTitle: "bale.deleted_title",
    successBody: "bale.deleted_body",
    failureTitle: "bale.delete_failed",
  },
} as const;

const instanceService = new InstanceService();

/**
 * Renders whether the bot currently points back at this Plane instance.
 */
function WebhookRegistrationBadge(props: { isRegistered: boolean }) {
  const { isRegistered } = props;
  const { t } = useAdminLanguage();

  return (
    <span
      className={cn(
        "rounded-full border border-subtle px-2 py-0.5 text-11 font-medium whitespace-nowrap",
        isRegistered ? "text-success-primary" : "text-tertiary"
      )}
    >
      {t(isRegistered ? "bale.registered" : "bale.not_registered")}
    </span>
  );
}

/**
 * Drives one of the instance level Bale webhook endpoints (register, unregister, status) from God Mode
 * and surfaces the message returned by the API when Bale rejects the call.
 */
export function BaleWebhookModal(props: Props) {
  const { action, isOpen, isBotTokenConfigured, handleClose, onPendingChange, onRegistered } = props;
  const { t } = useAdminLanguage();

  // state
  const [step, setStep] = useState<EBaleWebhookSteps>(EBaleWebhookSteps.CONFIRM);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<IBaleWebhookState | null>(null);

  // the bot token is what register authenticates with, so guard before touching Bale
  const isBlocked = action === "REGISTER" && !isBotTokenConfigured;
  const copy = ACTION_COPY[action];

  // reset state
  const resetState = () => {
    setStep(EBaleWebhookSteps.CONFIRM);
    setIsLoading(false);
    setError("");
    setResult(null);
  };

  const runAction = (): Promise<IBaleWebhookState> => {
    if (action === "REGISTER") return instanceService.registerBaleWebhook();
    if (action === "STATUS") return instanceService.baleWebhookStatus();
    // unregister answers with the smaller shape, so pad it to keep one result type in the UI
    return instanceService
      .unregisterBaleWebhook()
      .then((response) => ({ ...response, webhook_url: "", bot_username: "", bot_id: "" }));
  };

  const handleSubmit = async (e: ReactMouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    if (isBlocked || isLoading) return;

    setIsLoading(true);
    onPendingChange?.(true);
    setError("");
    await runAction()
      .then((response) => {
        setResult(response);
        setStep(EBaleWebhookSteps.SUCCESS);
        if (action === "REGISTER") onRegistered?.(response);
        return;
      })
      .catch((err) => {
        setError(err?.error || t("bale.request_failed"));
        setStep(EBaleWebhookSteps.FAILED);
      })
      .finally(() => {
        setIsLoading(false);
        onPendingChange?.(false);
      });
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        // do not let a running call be interrupted halfway through
        if (!open && !isLoading) handleClose();
      }}
      // reset after the close animation so the content does not flip back while fading out
      onOpenChangeComplete={(open) => {
        if (!open) resetState();
      }}
    >
      <DialogContent size="sm">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>
                {step === EBaleWebhookSteps.CONFIRM && t(copy.title)}
                {step === EBaleWebhookSteps.SUCCESS && t(copy.successTitle)}
                {step === EBaleWebhookSteps.FAILED && t(copy.failureTitle)}
              </DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody>
            {step === EBaleWebhookSteps.CONFIRM && action === "REGISTER" && (
              <div className="flex flex-col gap-y-4 text-13">
                <p>{t("bale.confirm_register")}</p>
                {isBotTokenConfigured ? (
                  <p>{t("bale.confirm_one_bot")}</p>
                ) : (
                  <p className="text-danger-primary">{t("bale.token_missing_body")}</p>
                )}
              </div>
            )}
            {step === EBaleWebhookSteps.CONFIRM && action === "STATUS" && (
              <div className="flex flex-col gap-y-4 text-13">
                <p>{t("bale.confirm_status")}</p>
              </div>
            )}
            {step === EBaleWebhookSteps.CONFIRM && action === "UNREGISTER" && (
              <div className="flex flex-col gap-y-4 text-13">
                <p className="text-danger-primary">{t("bale.confirm_delete")}</p>
                <p>{t("bale.confirm_delete_undo")}</p>
              </div>
            )}
            {step === EBaleWebhookSteps.SUCCESS && (
              <div className="flex flex-col gap-y-4 text-13">
                <p>{t(copy.successBody)}</p>
                {result && (
                  <div className="flex flex-col gap-y-2 rounded border border-subtle p-3">
                    <div className="flex items-center justify-between gap-4">
                      <span className="text-11 text-tertiary">{t("bale.webhook")}</span>
                      <WebhookRegistrationBadge isRegistered={result.is_registered} />
                    </div>
                    <div className="flex flex-col gap-y-1">
                      <span className="text-11 text-tertiary">{t("bale.registered_url")}</span>
                      <span className="font-mono text-11 break-all text-primary">
                        {result.webhook_url || t("bale.not_reported")}
                      </span>
                    </div>
                    <div className="flex flex-col gap-y-1">
                      <span className="text-11 text-tertiary">{t("bale.bot")}</span>
                      <span className="text-11 text-primary">
                        {result.bot_username || t("bale.not_reported")}
                        {result.bot_id ? ` · ${result.bot_id}` : ""}
                      </span>
                    </div>
                  </div>
                )}
              </div>
            )}
            {step === EBaleWebhookSteps.FAILED && (
              <div className="flex flex-col gap-y-4 text-13">
                <p className="text-danger-primary">{error}</p>
                <p>{t("bale.review")}</p>
              </div>
            )}
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            onClick={handleClose}
            disabled={isLoading}
            tabIndex={0}
            label={t(step === EBaleWebhookSteps.CONFIRM ? "common.cancel" : "common.close")}
          />
          {step === EBaleWebhookSteps.CONFIRM && (
            <Button
              variant={action === "UNREGISTER" ? "danger" : "primary"}
              size="md"
              stretch="auto"
              loading={isLoading}
              onClick={handleSubmit}
              disabled={isBlocked || isLoading}
              tabIndex={0}
              label={t(isLoading ? copy.runningLabel : copy.actionLabel)}
            />
          )}
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
