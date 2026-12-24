/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import React, { useState, useCallback, useMemo } from "react";
import { ChevronDownOutline, LockOutline } from "@makeplane/propel/icons";
import { PasswordInput, PasswordStrengthIndicator } from "@plane/blocks/auth";
import { cn } from "@plane/utils";

interface PasswordState {
  password: string;
  confirmPassword: string;
}

interface SetPasswordRootProps {
  onPasswordChange?: (password: string) => void;
  onConfirmPasswordChange?: (confirmPassword: string) => void;
  disabled?: boolean;
}

export function SetPasswordRoot({ onPasswordChange, onConfirmPasswordChange, disabled = false }: SetPasswordRootProps) {
  const { t } = useTranslation();
  const [isExpanded, setIsExpanded] = useState(false);
  const [passwordState, setPasswordState] = useState<PasswordState>({
    password: "",
    confirmPassword: "",
  });

  const handleToggleExpand = useCallback(() => {
    if (disabled) return;
    setIsExpanded((prev) => !prev);
  }, [disabled]);

  const handlePasswordChange = useCallback(
    (field: keyof PasswordState, value: string) => {
      setPasswordState((prev) => {
        const newState = { ...prev, [field]: value };

        // Notify parent component when password changes
        if (field === "password" && onPasswordChange) {
          onPasswordChange(value);
        }
        if (field === "confirmPassword" && onConfirmPasswordChange) {
          onConfirmPasswordChange(value);
        }

        return newState;
      });
    },
    [onPasswordChange, onConfirmPasswordChange]
  );

  const isPasswordValid = useMemo(() => {
    const { password, confirmPassword } = passwordState;
    return password.length >= 8 && password === confirmPassword;
  }, [passwordState]);

  const hasPasswordMismatch = useMemo(() => {
    const { password, confirmPassword } = passwordState;
    return confirmPassword.length > 0 && password !== confirmPassword;
  }, [passwordState]);

  const chevronIconClasses = useMemo(
    () =>
      `w-4 h-4 text-placeholder transition-transform duration-300 ease-in-out ${isExpanded ? "rotate-180" : "rotate-0"}`,
    [isExpanded]
  );

  const expandedContentClasses = useMemo(
    () =>
      `flex flex-col gap-4 transition-all duration-300 ease-in-out overflow-hidden px-3 ${
        isExpanded ? "max-h-96 opacity-100" : "max-h-0 opacity-0"
      }`,
    [isExpanded]
  );

  return (
    <div className={`flex flex-col overflow-hidden rounded-lg bg-surface-2 transition-all duration-300 ease-in-out`}>
      <button
        type="button"
        className={cn(
          "flex w-full items-center justify-between px-3 py-2 text-left text-body-xs-regular transition-colors duration-200",
          disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer",
          isExpanded && "pb-1"
        )}
        aria-expanded={isExpanded}
        disabled={disabled}
        onClick={handleToggleExpand}
      >
        <div className="flex items-center gap-1 text-tertiary">
          <LockOutline className="size-3" />
          <span className="font-medium">{t("onboarding.profile.set_password")}</span>
          <span>{t("onboarding.profile.optional")}</span>
        </div>
        <div className="flex items-center gap-2 text-placeholder">
          <ChevronDownOutline className={chevronIconClasses} />
        </div>
      </button>

      <div className={expandedContentClasses}>
        {/* Password input */}
        <div className="flex transform flex-col gap-2 pt-1 transition-all duration-300 ease-in-out">
          <PasswordInput
            id="password"
            label={t("onboarding.profile.password_label")}
            value={passwordState.password}
            onChange={(value) => handlePasswordChange("password", value)}
            placeholder={t("onboarding.profile.set_password")}
            className="transition-all duration-200"
          />
          {passwordState.password.length > 0 && <PasswordStrengthIndicator password={passwordState.password} />}
        </div>

        <div className="flex flex-col gap-2 pb-2">
          {/* Confirm password input */}
          <div className="transform transition-all delay-100 duration-300 ease-in-out">
            <PasswordInput
              id="confirm-password"
              label={t("onboarding.profile.confirm_password")}
              value={passwordState.confirmPassword}
              onChange={(value) => handlePasswordChange("confirmPassword", value)}
              placeholder={t("onboarding.profile.confirm_password")}
              className="transition-all duration-200"
            />
            {hasPasswordMismatch && (
              <p className="mt-1 text-caption-sm-regular text-danger-primary">
                {t("onboarding.profile.passwords_mismatch")}
              </p>
            )}
            {isPasswordValid && (
              <p className="mt-1 text-caption-sm-regular text-success-primary">
                {t("onboarding.profile.passwords_match")}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
