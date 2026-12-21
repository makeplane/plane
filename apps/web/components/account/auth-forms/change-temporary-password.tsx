import type { FormEvent } from "react";
import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import { InputField } from "@makeplane/propel/components/input-field";
import { HideOutline, ShowOutline } from "@makeplane/propel/icons";
import { Button } from "@makeplane/propel/components/button";
import { E_PASSWORD_STRENGTH } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import { getPasswordStrength } from "@plane/utils";
// local components
import { FormContainer } from "./common/container";
import { AuthFormHeader } from "./common/header";
// services
import { AuthService } from "@/services/auth.service";

const authService = new AuthService();

export const ChangeTemporaryPasswordForm = observer(function ChangeTemporaryPasswordForm() {
  const { t } = useTranslation();
  const [formData, setFormData] = useState({
    old_password: "",
    new_password: "",
    confirm_password: "",
  });
  const [showPasswords, setShowPasswords] = useState({
    old_password: false,
    new_password: false,
    confirm_password: false,
  });
  const [csrfToken, setCsrfToken] = useState<string | undefined>(undefined);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (csrfToken === undefined) {
      authService
        .requestCSRFToken()
        .then((data) => data?.csrf_token && setCsrfToken(data.csrf_token))
        .catch(() => undefined);
    }
  }, [csrfToken]);

  const passwordsMatch = formData.new_password === formData.confirm_password;
  const isNewPasswordStrong =
    getPasswordStrength(formData.new_password) === E_PASSWORD_STRENGTH.STRENGTH_VALID;
  const isButtonDisabled = useMemo(
    () =>
      isSubmitting ||
      !csrfToken ||
      !formData.old_password ||
      !formData.new_password ||
      !passwordsMatch ||
      !isNewPasswordStrong,
    [csrfToken, formData, isNewPasswordStrong, isSubmitting, passwordsMatch]
  );

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isButtonDisabled || !csrfToken) return;
    try {
      setIsSubmitting(true);
      setErrorMessage(null);
      await authService.changeTemporaryPassword(csrfToken, {
        old_password: formData.old_password,
        new_password: formData.new_password,
      });
      setToast({
        type: "success",
        title: t("success"),
        message: t("governance.password_changed"),
      });
      window.location.assign("/");
    } catch (error: unknown) {
      let message = t("error");
      if (error && typeof error === "object") {
        const err = error as { error?: string; error_message?: string };
        message = err.error || err.error_message || message;
      }
      setErrorMessage(message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const renderPasswordField = (
    key: "old_password" | "new_password" | "confirm_password",
    label: string,
    placeholder: string,
    autoComplete: string
  ) => (
    <InputField
      size="xl"
      orientation="vertical"
      label={label}
      type={showPasswords[key] ? "text" : "password"}
      name={key}
      id={key}
      value={formData[key]}
      onChange={(event) => setFormData({ ...formData, [key]: event.target.value })}
      placeholder={placeholder}
      autoComplete={autoComplete}
      endIcon={
        <button
          type="button"
          onClick={() => setShowPasswords({ ...showPasswords, [key]: !showPasswords[key] })}
          className="grid size-5 shrink-0 place-items-center"
          aria-label={t(
            showPasswords[key] ? "aria_labels.auth_forms.hide_password" : "aria_labels.auth_forms.show_password"
          )}
        >
          {showPasswords[key] ? (
            <HideOutline className="size-5 text-placeholder" />
          ) : (
            <ShowOutline className="size-5 text-placeholder" />
          )}
        </button>
      }
    />
  );

  return (
    <FormContainer>
      <AuthFormHeader
        title={t("governance.change_temporary_password")}
        description={t("governance.temporary_password_hint")}
      />
      <form className="space-y-4" onSubmit={(event) => void handleSubmit(event)}>
        {renderPasswordField(
          "old_password",
          t("governance.current_temporary_password"),
          t("governance.current_temporary_password"),
          "current-password"
        )}
        {renderPasswordField(
          "new_password",
          t("governance.new_password"),
          t("governance.new_password"),
          "new-password"
        )}
        {renderPasswordField(
          "confirm_password",
          t("governance.confirm_new_password"),
          t("governance.confirm_new_password"),
          "new-password"
        )}
        {Boolean(formData.confirm_password) && !passwordsMatch && (
          <p className="text-body-xs-regular text-danger-primary">{t("governance.password_mismatch")}</p>
        )}
        {errorMessage && (
          <div className="rounded-md border border-danger-subtle bg-danger-subtle px-3 py-2 text-body-xs-regular text-danger-primary">
            {errorMessage}
          </div>
        )}
        <Button
          type="submit"
          variant="primary"
          size="lg"
          stretch="full"
          loading={isSubmitting}
          disabled={isButtonDisabled}
          label={t("governance.update_password")}
        />
      </form>
    </FormContainer>
  );
});
