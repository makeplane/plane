/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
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
import type { TInstanceNotificationChannel } from "@plane/types";
import { useAdminLanguage } from "@/hooks/use-admin-language";

type Props = {
  channel: TInstanceNotificationChannel;
  channelName: string;
  isOpen: boolean;
  handleClose: () => void;
};

enum ECredentialsCheckSteps {
  CHECK_CREDENTIALS = "CHECK_CREDENTIALS",
  SUCCESS = "SUCCESS",
  FAILED = "FAILED",
}

const instanceService = new InstanceService();

/**
 * Runs the instance level credentials check for a single notification channel and
 * surfaces the message returned by the API when the provider rejects the credentials.
 */
export function CheckChannelCredentialsModal(props: Props) {
  const { channel, channelName, isOpen, handleClose } = props;
  const { t } = useAdminLanguage();

  // state
  const [checkStep, setCheckStep] = useState<ECredentialsCheckSteps>(ECredentialsCheckSteps.CHECK_CREDENTIALS);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");

  // reset state
  const resetState = () => {
    setCheckStep(ECredentialsCheckSteps.CHECK_CREDENTIALS);
    setIsLoading(false);
    setError("");
  };

  const handleSubmit = async (e: React.MouseEvent<HTMLButtonElement, MouseEvent>) => {
    e.preventDefault();

    setIsLoading(true);
    await instanceService
      .checkNotificationChannelCredentials(channel)
      .then(() => {
        setCheckStep(ECredentialsCheckSteps.SUCCESS);
        return;
      })
      .catch((err) => {
        setError(err?.error || t("notify.verify_failed", { channel: channelName }));
        setCheckStep(ECredentialsCheckSteps.FAILED);
      })
      .finally(() => {
        setIsLoading(false);
      });
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) handleClose();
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
                {checkStep === ECredentialsCheckSteps.CHECK_CREDENTIALS &&
                  t("notify.check_title", { channel: channelName })}
                {checkStep === ECredentialsCheckSteps.SUCCESS && t("notify.check_valid")}
                {checkStep === ECredentialsCheckSteps.FAILED && t("notify.check_failed")}
              </DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody>
            {checkStep === ECredentialsCheckSteps.CHECK_CREDENTIALS && (
              <div className="flex flex-col gap-y-4 text-13">
                <p>{t("notify.check_body", { channel: channelName })}</p>
              </div>
            )}
            {checkStep === ECredentialsCheckSteps.SUCCESS && (
              <div className="flex flex-col gap-y-4 text-13">
                <p>{t("notify.check_reached", { channel: channelName })}</p>
                <p>{t("notify.check_subscribe", { channel: channelName })}</p>
              </div>
            )}
            {checkStep === ECredentialsCheckSteps.FAILED && (
              <div className="flex flex-col gap-y-4 text-13">
                <p className="text-13 text-danger-primary">{error}</p>
                <p>{t("notify.check_review")}</p>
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
            tabIndex={0}
            label={t(checkStep === ECredentialsCheckSteps.CHECK_CREDENTIALS ? "common.cancel" : "common.close")}
          />
          {checkStep === ECredentialsCheckSteps.CHECK_CREDENTIALS && (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              loading={isLoading}
              onClick={handleSubmit}
              tabIndex={0}
              label={t(isLoading ? "notify.checking" : "notify.check")}
            />
          )}
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
