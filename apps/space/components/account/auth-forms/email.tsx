/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { FormEvent } from "react";
import { useMemo, useRef, useState } from "react";
import { observer } from "mobx-react";
// icons
import { CloseCircleOutline, WarningCircleOutline } from "@makeplane/propel/icons";
// types
import { useTranslation } from "@plane/i18n";
import { Button } from "@makeplane/propel/components/button";
import type { IEmailCheckData } from "@plane/types";
// ui
import { Input } from "@makeplane/propel/components/input";
// helpers
import { cn } from "@plane/utils";
import { checkEmailValidity } from "@/helpers/string.helper";

type TAuthEmailForm = {
  defaultEmail: string;
  onSubmit: (data: IEmailCheckData) => Promise<void>;
};

export const AuthEmailForm = observer(function AuthEmailForm(props: TAuthEmailForm) {
  const { onSubmit, defaultEmail } = props;
  const { t } = useTranslation();
  // states
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [email, setEmail] = useState(defaultEmail);

  const emailError = useMemo(
    () => (email && !checkEmailValidity(email) ? { email: t("auth.common.email.errors.invalid") } : undefined),
    [email, t]
  );

  const handleFormSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsSubmitting(true);
    const payload: IEmailCheckData = {
      email: email,
    };
    await onSubmit(payload);
    setIsSubmitting(false);
  };

  const isButtonDisabled = email.length === 0 || Boolean(emailError?.email) || isSubmitting;

  const [isFocused, setIsFocused] = useState(true);
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <form onSubmit={handleFormSubmit} className="mt-5 space-y-4">
      <div className="space-y-1">
        <label className="text-body-xs-medium text-tertiary" htmlFor="email">
          {t("auth.common.email.label")}
        </label>
        <div
          className={cn(
            `relative flex h-10 items-center rounded-md border bg-surface-1 px-3 [&_input]:disable-autofill-style`,
            !isFocused && Boolean(emailError?.email) ? `border-danger-strong` : `border-subtle`
          )}
          onFocus={() => {
            setIsFocused(true);
          }}
          onBlur={() => {
            setIsFocused(false);
          }}
        >
          <Input
            id="email"
            name="email"
            type="email"
            size="xl"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder={t("auth.common.email.placeholder")}
            autoComplete="off"
            // oxlint-disable-next-line jsx-a11y/no-autofocus -- sole primary field of a dedicated auth step; matches standard sign-in flows
            autoFocus
            ref={inputRef}
          />
          {email.length > 0 && (
            <button
              type="button"
              aria-label={t("auth_flow.space.clear_email")}
              onClick={() => {
                setEmail("");
                inputRef.current?.focus();
              }}
              tabIndex={-1}
            >
              <CloseCircleOutline className="h-10 w-11 px-3 text-caption-sm-regular text-placeholder hover:cursor-pointer" />
            </button>
          )}
        </div>
        {emailError?.email && !isFocused && (
          <p className="flex items-center gap-1 px-0.5 text-caption-sm-regular text-danger-primary">
            <WarningCircleOutline height={12} width={12} />
            {emailError.email}
          </p>
        )}
      </div>
      <Button
        type="submit"
        variant="primary"
        size="lg"
        stretch="full"
        disabled={isButtonDisabled}
        loading={isSubmitting}
        label={t("onboarding.common.continue")}
      />
    </form>
  );
});
