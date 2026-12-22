/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
// icons
import { HideOutline, ShowOutline } from "@makeplane/propel/icons";
// plane internal packages
import { API_BASE_URL, E_PASSWORD_STRENGTH } from "@plane/constants";
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { PasswordStrengthIndicator } from "@plane/blocks/auth";
import { Banner } from "@makeplane/propel/components/banner";
import { getPasswordStrength, validatePersonName, validateCompanyName } from "@plane/utils";
// components
import { AuthHeader } from "@/app/(all)/(home)/auth-header";
import { FormHeader } from "./form-header";
// hooks
import { useCsrfToken } from "@/hooks/use-csrf-token";
import { useAdminLanguage } from "@/hooks/use-admin-language";

// error codes
enum EErrorCodes {
  INSTANCE_NOT_CONFIGURED = "INSTANCE_NOT_CONFIGURED",
  ADMIN_ALREADY_EXIST = "ADMIN_ALREADY_EXIST",
  REQUIRED_EMAIL_PASSWORD_FIRST_NAME = "REQUIRED_EMAIL_PASSWORD_FIRST_NAME",
  INVALID_EMAIL = "INVALID_EMAIL",
  INVALID_PASSWORD = "INVALID_PASSWORD",
  USER_ALREADY_EXISTS = "USER_ALREADY_EXISTS",
}

type TError = {
  type: EErrorCodes | undefined;
  message: string | undefined;
};

// form data
type TFormData = {
  first_name: string;
  last_name: string;
  email: string;
  company_name: string;
  password: string;
  confirm_password?: string;
};

const defaultFromData: TFormData = {
  first_name: "",
  last_name: "",
  email: "",
  company_name: "",
  password: "",
};

export function InstanceSetupForm() {
  // search params
  const searchParams = useSearchParams();
  const { t } = useAdminLanguage();
  const firstNameParam = searchParams?.get("first_name") || undefined;
  const lastNameParam = searchParams?.get("last_name") || undefined;
  const companyParam = searchParams?.get("company") || undefined;
  const emailParam = searchParams?.get("email") || undefined;
  const errorCode = searchParams?.get("error_code") || undefined;
  const errorMessage = searchParams?.get("error_message") || undefined;
  // state
  const [showPassword, setShowPassword] = useState({
    password: false,
    retypePassword: false,
  });
  const csrfToken = useCsrfToken();
  const [formData, setFormData] = useState<TFormData>(defaultFromData);
  const [isPasswordInputFocused, setIsPasswordInputFocused] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRetryPasswordInputFocused, setIsRetryPasswordInputFocused] = useState(false);

  const handleShowPassword = (key: keyof typeof showPassword) =>
    setShowPassword((prev) => ({ ...prev, [key]: !prev[key] }));

  const handleFormChange = (key: keyof TFormData, value: string | boolean) =>
    setFormData((prev) => ({ ...prev, [key]: value }));

  useEffect(() => {
    if (firstNameParam) setFormData((prev) => ({ ...prev, first_name: firstNameParam }));
    if (lastNameParam) setFormData((prev) => ({ ...prev, last_name: lastNameParam }));
    if (companyParam) setFormData((prev) => ({ ...prev, company_name: companyParam }));
    if (emailParam) setFormData((prev) => ({ ...prev, email: emailParam }));
  }, [firstNameParam, lastNameParam, companyParam, emailParam]);

  // derived values
  const errorData: TError = useMemo(() => {
    if (errorCode && errorMessage) {
      switch (errorCode) {
        case EErrorCodes.INSTANCE_NOT_CONFIGURED:
          return { type: EErrorCodes.INSTANCE_NOT_CONFIGURED, message: errorMessage };
        case EErrorCodes.ADMIN_ALREADY_EXIST:
          return { type: EErrorCodes.ADMIN_ALREADY_EXIST, message: errorMessage };
        case EErrorCodes.REQUIRED_EMAIL_PASSWORD_FIRST_NAME:
          return { type: EErrorCodes.REQUIRED_EMAIL_PASSWORD_FIRST_NAME, message: errorMessage };
        case EErrorCodes.INVALID_EMAIL:
          return { type: EErrorCodes.INVALID_EMAIL, message: errorMessage };
        case EErrorCodes.INVALID_PASSWORD:
          return { type: EErrorCodes.INVALID_PASSWORD, message: errorMessage };
        case EErrorCodes.USER_ALREADY_EXISTS:
          return { type: EErrorCodes.USER_ALREADY_EXISTS, message: errorMessage };
        default:
          return { type: undefined, message: undefined };
      }
    } else return { type: undefined, message: undefined };
  }, [errorCode, errorMessage]);

  const isButtonDisabled = useMemo(
    () =>
      isSubmitting ||
      !csrfToken ||
      !formData.first_name ||
      !formData.email ||
      !formData.password ||
      getPasswordStrength(formData.password) !== E_PASSWORD_STRENGTH.STRENGTH_VALID ||
      formData.password !== formData.confirm_password,
    [csrfToken, formData.confirm_password, formData.email, formData.first_name, formData.password, isSubmitting]
  );

  const password = formData?.password ?? "";
  const confirmPassword = formData?.confirm_password ?? "";
  const renderPasswordMatchError = !isRetryPasswordInputFocused || confirmPassword.length >= password.length;

  return (
    <>
      <AuthHeader />
      <div className="mt-10 flex w-full flex-grow flex-col items-center justify-center py-6">
        <div className="relative flex w-full max-w-[22.5rem] flex-col gap-6">
          <FormHeader heading={t("setup.title")} subHeading={t("setup.subtitle")} />
          {errorData.type &&
            errorData?.message &&
            ![EErrorCodes.INVALID_EMAIL, EErrorCodes.INVALID_PASSWORD].includes(errorData.type) && (
              <Banner placement="inline" variant="danger" description={errorData?.message} />
            )}
          <form
            className="space-y-4"
            method="POST"
            action={`${API_BASE_URL}/api/instances/admins/sign-up/`}
            onSubmit={() => setIsSubmitting(true)}
            onError={() => setIsSubmitting(false)}
          >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            <input type="hidden" name="is_telemetry_enabled" value="False" />

            <div className="flex flex-col items-center gap-4 sm:flex-row">
              <div className="w-full">
                <InputField
                  size="xl"
                  id="first_name"
                  name="first_name"
                  type="text"
                  placeholder={t("setup.first_name_placeholder")}
                  value={formData.first_name}
                  onChange={(e) => {
                    const validation = validatePersonName(e.target.value);
                    if (validation === true || e.target.value === "") {
                      handleFormChange("first_name", e.target.value);
                    }
                  }}
                  autoComplete="off"
                  // oxlint-disable-next-line jsx-a11y/no-autofocus -- first field of the one-time instance setup page
                  autoFocus
                  maxLength={50}
                  orientation="vertical"
                  label={t("setup.first_name")}
                  required
                />
              </div>
              <div className="w-full">
                <InputField
                  size="xl"
                  id="last_name"
                  name="last_name"
                  type="text"
                  placeholder={t("setup.last_name_placeholder")}
                  value={formData.last_name}
                  onChange={(e) => {
                    const validation = validatePersonName(e.target.value);
                    if (validation === true || e.target.value === "") {
                      handleFormChange("last_name", e.target.value);
                    }
                  }}
                  autoComplete="off"
                  maxLength={50}
                  orientation="vertical"
                  label={t("setup.last_name")}
                  required
                />
              </div>
            </div>

            <InputField
              size="xl"
              id="email"
              name="email"
              type="email"
              placeholder="name@company.com"
              value={formData.email}
              onChange={(e) => handleFormChange("email", e.target.value)}
              aria-invalid={errorData.type === EErrorCodes.INVALID_EMAIL}
              autoComplete="off"
              orientation="vertical"
              label={t("signin.email")}
              required
              error={errorData.type === EErrorCodes.INVALID_EMAIL && errorData.message ? errorData.message : undefined}
            />

            <InputField
              size="xl"
              id="company_name"
              name="company_name"
              type="text"
              placeholder={t("setup.company")}
              value={formData.company_name}
              onChange={(e) => {
                const validation = validateCompanyName(e.target.value, false);
                if (validation === true || e.target.value === "") {
                  handleFormChange("company_name", e.target.value);
                }
              }}
              maxLength={80}
              orientation="vertical"
              label={t("setup.company")}
              required
            />

            <div className="w-full space-y-1">
              <InputField
                size="xl"
                id="password"
                name="password"
                type={showPassword.password ? "text" : "password"}
                placeholder={t("setup.new_password")}
                value={formData.password}
                onChange={(e) => handleFormChange("password", e.target.value)}
                aria-invalid={errorData.type === EErrorCodes.INVALID_PASSWORD}
                onFocus={() => setIsPasswordInputFocused(true)}
                onBlur={() => setIsPasswordInputFocused(false)}
                autoComplete="new-password"
                orientation="vertical"
                label={t("setup.set_password")}
                required
                error={
                  errorData.type === EErrorCodes.INVALID_PASSWORD && errorData.message ? errorData.message : undefined
                }
                endIcon={
                  <IconButton
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-label={t(showPassword.password ? "common.hide_password" : "common.show_password")}
                    aria-pressed={showPassword.password}
                    icon={<Icon icon={showPassword.password ? HideOutline : ShowOutline} />}
                    onClick={() => handleShowPassword("password")}
                  />
                }
              />
              <PasswordStrengthIndicator password={formData.password} isFocused={isPasswordInputFocused} />
            </div>

            <div className="w-full space-y-1">
              <InputField
                size="xl"
                type={showPassword.retypePassword ? "text" : "password"}
                id="confirm_password"
                name="confirm_password"
                value={formData.confirm_password}
                onChange={(e) => handleFormChange("confirm_password", e.target.value)}
                placeholder={t("setup.confirm_password")}
                onFocus={() => setIsRetryPasswordInputFocused(true)}
                onBlur={() => setIsRetryPasswordInputFocused(false)}
                autoComplete="new-password"
                orientation="vertical"
                label={t("setup.confirm_password")}
                required
                endIcon={
                  <IconButton
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-label={t(showPassword.retypePassword ? "common.hide_password" : "common.show_password")}
                    aria-pressed={showPassword.retypePassword}
                    icon={<Icon icon={showPassword.retypePassword ? HideOutline : ShowOutline} />}
                    onClick={() => handleShowPassword("retypePassword")}
                  />
                }
              />
              {!!formData.confirm_password &&
                formData.password !== formData.confirm_password &&
                renderPasswordMatchError && (
                  <span className="text-body-xs-regular text-danger-primary">{t("setup.mismatch")}</span>
                )}
            </div>
            <div className="py-2">
              <Button
                type="submit"
                variant="primary"
                size="lg"
                stretch="full"
                disabled={isButtonDisabled}
                loading={isSubmitting}
                label={t("setup.continue")}
              />
            </div>
          </form>
        </div>
      </div>
    </>
  );
}
