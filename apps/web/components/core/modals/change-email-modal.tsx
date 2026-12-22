/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
import type { Control } from "react-hook-form";
// plane imports
import { Field } from "@makeplane/propel/components/field";
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { useTranslation } from "@plane/i18n";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { setToast } from "@plane/blocks/toast";
// helpers
import { authErrorHandler } from "@/helpers/authentication.helper";
import type { EAuthenticationErrorCodes } from "@/helpers/authentication.helper";
// hooks
import { useUser } from "@/hooks/store/user";
// services
import { AuthService } from "@/services/auth.service";
import userService from "@/services/user.service";

type Props = { isOpen: boolean; onClose: () => void };

type TModalStep = "EMAIL" | "UNIQUE_CODE";
type TConfirmationField = "code" | "current_email_code" | "current_password";
type TChangeEmailForm = { email: string } & Record<TConfirmationField, string>;
type TConfirmationError = {
  error?: string;
  message?: string;
  field?: TConfirmationField;
  reason?: "required" | "invalid" | "expired" | "too_many_attempts";
};

const defaultValues: TChangeEmailForm = { email: "", code: "", current_email_code: "", current_password: "" };

// service initialization
const authService = new AuthService();

type TConfirmationInputProps = {
  control: Control<TChangeEmailForm>;
  name: TConfirmationField;
  label: string;
  helperText: string;
  placeholder: string;
  requiredMessage: string;
  error?: string;
};

function ConfirmationInput(props: TConfirmationInputProps) {
  const { control, name, label, helperText, placeholder, requiredMessage, error } = props;
  const isPassword = name === "current_password";

  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={name} className="text-body-xs-medium text-secondary">
        {label}
      </label>
      <Controller
        control={control}
        name={name}
        rules={{ required: requiredMessage }}
        render={({ field: { value, onChange, ref } }) => (
          <Field name={name} invalid={Boolean(error)}>
            <InputGroup size="2xl">
              <Input
                size="2xl"
                id={name}
                name={name}
                type={isPassword ? "password" : "text"}
                value={value}
                onChange={onChange}
                ref={ref}
                placeholder={placeholder}
                required
                autoComplete={isPassword ? "current-password" : "off"}
                aria-describedby={error ? `${name}-helper ${name}-error` : `${name}-helper`}
                // oxlint-disable-next-line jsx-a11y/no-autofocus -- the first field of the step the user just moved to
                autoFocus={name === "code"}
              />
            </InputGroup>
          </Field>
        )}
      />
      <span
        id={`${name}-helper`}
        className={`text-caption-sm-regular ${isPassword ? "text-tertiary" : "text-success-primary"}`}
      >
        {helperText}
      </span>
      {error && (
        <span id={`${name}-error`} className="text-caption-sm-regular text-danger-primary">
          {error}
        </span>
      )}
    </div>
  );
}

export const ChangeEmailModal = observer(function ChangeEmailModal(props: Props) {
  const { isOpen, onClose } = props;
  // states
  const [currentStep, setCurrentStep] = useState<TModalStep>("EMAIL");
  // what the API asks for besides the code sent to the new email
  const [confirmWith, setConfirmWith] = useState<"code" | "password">("code");
  // store hooks
  const { data: currentUser, signOut } = useUser();
  const { t } = useTranslation();
  const changeEmailT = (path: string, params?: Record<string, string>) =>
    t(`account_settings.profile.change_email_modal.${path}`, params);
  // form info
  const {
    handleSubmit,
    control,
    setError,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<TChangeEmailForm>({ defaultValues });

  const secondStep = currentStep === "UNIQUE_CODE";
  const secondField: TConfirmationField = confirmWith === "password" ? "current_password" : "current_email_code";

  const handleClose = () => {
    reset({ ...defaultValues });
    setCurrentStep("EMAIL");
    onClose();
  };

  const handleSignOut = async () => {
    await signOut().catch(() =>
      setToast({
        type: "error",
        title: t("auth.sign_out.toast.error.title"),
        message: t("auth.sign_out.toast.error.message"),
      })
    );
  };

  const getConfirmationErrorMessage = ({ error, message, field, reason }: TConfirmationError) => {
    switch (reason) {
      case "invalid":
        return changeEmailT(
          field === "current_password" ? "form.current_password.errors.invalid" : "form.code.errors.invalid"
        );
      case "expired":
      case "too_many_attempts":
        return changeEmailT(`form.code.errors.${reason}`);
      default:
        return error || message || changeEmailT("form.code.errors.invalid");
    }
  };

  const onSubmit = async (formData: TChangeEmailForm) => {
    if (currentStep === "UNIQUE_CODE") {
      // Step 2: Verify the code and update email
      try {
        await userService.verifyEmailCode({
          email: formData.email,
          code: formData.code,
          [secondField]: formData[secondField],
        });

        setToast({
          type: "success",
          title: changeEmailT("toasts.success_title"),
          message: changeEmailT("toasts.success_message"),
        });

        // Sign out the user after successful email update
        await handleSignOut();
        handleClose();
      } catch (error: unknown) {
        const confirmationError = (error ?? {}) as TConfirmationError;
        setError(confirmationError.field === secondField ? secondField : "code", {
          type: "custom",
          message: getConfirmationErrorMessage(confirmationError),
        });
      }
      return;
    }

    // Step 1: Check email and generate verification code
    try {
      // Get CSRF token
      const csrfToken = await authService.requestCSRFToken().then((data) => data?.csrf_token);
      if (!csrfToken) throw new Error("CSRF token not found");

      // Check if email is available
      const emailCheckResponse = await userService.checkEmail(csrfToken, formData.email);

      // Check if email already exists
      if (emailCheckResponse?.existing === true) {
        setError("email", { type: "custom", message: changeEmailT("form.email.errors.exists") });
        return;
      }

      // Generate the verification codes and send them
      const { confirm_with } = await userService.generateEmailCode({ email: formData.email });
      setConfirmWith(confirm_with);

      // Move to verification code step
      setCurrentStep("UNIQUE_CODE");
    } catch (error: unknown) {
      // Extract error code and message from backend response
      const err = error as { error_code?: number | string; error_message?: string };
      const errorCode = err?.error_code?.toString();

      // Use authErrorHandler to get user-friendly error message
      const errorInfo = errorCode ? authErrorHandler(errorCode as EAuthenticationErrorCodes) : undefined;

      // Get error message from handler or fallback
      const errorMessage = errorInfo
        ? typeof errorInfo.message === "string"
          ? errorInfo.message
          : String(errorInfo.message)
        : err?.error_message || changeEmailT("form.email.errors.validation_failed");

      setError("email", { type: "custom", message: errorMessage });
    }
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
    >
      <DialogContent size="md">
        <form onSubmit={handleSubmit(onSubmit)} className="flex min-h-0 flex-1 flex-col" noValidate>
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{changeEmailT("title")}</DialogTitle>
                <DialogDescription>{changeEmailT("description")}</DialogDescription>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="space-y-4">
                <div className="flex flex-col gap-1">
                  {secondStep && (
                    <h4 className="text-body-xs-medium text-secondary">{changeEmailT("form.email.label")}</h4>
                  )}
                  <Controller
                    control={control}
                    name="email"
                    rules={{
                      required: changeEmailT("form.email.errors.required"),
                      pattern: {
                        value: /^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$/i,
                        message: changeEmailT("form.email.errors.invalid"),
                      },
                    }}
                    render={({ field: { value, onChange, ref } }) => (
                      <Field name="email" invalid={Boolean(errors.email)}>
                        <InputGroup size="2xl">
                          <Input
                            size="2xl"
                            id="email"
                            name="email"
                            type="email"
                            value={value}
                            onChange={onChange}
                            ref={ref}
                            placeholder={changeEmailT("form.email.placeholder")}
                            required
                            autoComplete="off"
                            disabled={secondStep}
                          />
                        </InputGroup>
                      </Field>
                    )}
                  />
                  {errors?.email && (
                    <span className="text-caption-sm-regular text-danger-primary">{errors?.email?.message}</span>
                  )}
                </div>

                {secondStep && (
                  <>
                    <ConfirmationInput
                      control={control}
                      name="code"
                      label={changeEmailT("form.code.label")}
                      helperText={changeEmailT("form.code.helper_text")}
                      placeholder={changeEmailT("form.code.placeholder")}
                      requiredMessage={changeEmailT("form.code.errors.required")}
                      error={errors.code?.message}
                    />
                    {confirmWith === "password" ? (
                      <ConfirmationInput
                        control={control}
                        name="current_password"
                        label={t("auth.common.password.current_password.label")}
                        helperText={changeEmailT("form.current_password.helper_text")}
                        placeholder={t("auth.common.password.placeholder")}
                        requiredMessage={t("auth.common.password.errors.empty")}
                        error={errors.current_password?.message}
                      />
                    ) : (
                      <ConfirmationInput
                        control={control}
                        name="current_email_code"
                        label={changeEmailT("form.current_email_code.label")}
                        helperText={changeEmailT("form.current_email_code.helper_text", {
                          email: currentUser?.email ?? "",
                        })}
                        placeholder={changeEmailT("form.code.placeholder")}
                        requiredMessage={changeEmailT("form.code.errors.required")}
                        error={errors.current_email_code?.message}
                      />
                    )}
                  </>
                )}
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button
              type="button"
              variant="secondary"
              size="md"
              stretch="auto"
              label={changeEmailT("actions.cancel")}
              onClick={handleClose}
            />
            <Button
              type="submit"
              variant="primary"
              size="md"
              stretch="auto"
              label={
                isSubmitting
                  ? changeEmailT("states.sending")
                  : secondStep
                    ? changeEmailT("actions.confirm")
                    : changeEmailT("actions.continue")
              }
              disabled={isSubmitting}
            />
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
});
