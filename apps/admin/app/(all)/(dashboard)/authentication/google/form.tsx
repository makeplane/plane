/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEmpty } from "lodash-es";
// plane internal packages
import { API_BASE_URL } from "@plane/constants";
import type { IFormattedInstanceConfiguration, TInstanceGoogleAuthenticationConfigurationKeys } from "@plane/types";
// components
import { CodeBlock } from "@/components/common/code-block";
import type { TControllerInputFormField } from "@/components/common/controller-input";
import type { TControllerSwitchFormField } from "@/components/common/controller-switch";
import type { TCopyField } from "@/components/common/copy-field";
import { OAuthProviderForm } from "@/components/authentication/oauth-provider-form";
// hooks
import { useOAuthProviderConfigForm } from "@/hooks/use-oauth-provider-config-form";
import { useAdminLanguage } from "@/hooks/use-admin-language";
import { RichMessage } from "@/components/common/rich-message";

type Props = {
  config: IFormattedInstanceConfiguration;
};

type GoogleConfigFormValues = Record<TInstanceGoogleAuthenticationConfigurationKeys, string>;

const GOOGLE_FORM_SWITCH_FIELD: TControllerSwitchFormField<GoogleConfigFormValues> = {
  name: "ENABLE_GOOGLE_SYNC",
  label: "Google",
};

export function InstanceGoogleConfigForm(props: Props) {
  const { config } = props;
  const { t } = useAdminLanguage();
  // form data
  const {
    control,
    formState: { errors },
    onSave,
  } = useOAuthProviderConfigForm<GoogleConfigFormValues>("Google", {
    GOOGLE_CLIENT_ID: config["GOOGLE_CLIENT_ID"],
    GOOGLE_CLIENT_SECRET: config["GOOGLE_CLIENT_SECRET"],
    ENABLE_GOOGLE_SYNC: config["ENABLE_GOOGLE_SYNC"] || "0",
  });

  const originURL = !isEmpty(API_BASE_URL) ? API_BASE_URL : typeof window !== "undefined" ? window.location.origin : "";

  const GOOGLE_FORM_FIELDS: TControllerInputFormField<GoogleConfigFormValues>[] = [
    {
      key: "GOOGLE_CLIENT_ID",
      type: "text",
      label: t("auth.client_id"),
      description: (
        <RichMessage
          template={t("auth.google_id_hint")}
          parts={{
            link: (
              <a
                href="https://developers.google.com/identity/protocols/oauth2/javascript-implicit-flow#creatingcred"
                target="_blank"
                className="text-accent-primary hover:underline"
                rel="noreferrer"
                aria-label={t("auth.google_id_aria")}
              >
                {t("common.learn_more")}
              </a>
            ),
          }}
        />
      ),
      placeholder: "840195096245-0p2tstej9j5nc4l8o1ah2dqondscqc1g.apps.googleusercontent.com",
      error: Boolean(errors.GOOGLE_CLIENT_ID),
      required: true,
    },
    {
      key: "GOOGLE_CLIENT_SECRET",
      type: "password",
      label: t("auth.client_secret"),
      description: (
        <RichMessage
          template={t("auth.google_secret_hint")}
          parts={{
            link: (
              <a
                href="https://developers.google.com/identity/oauth2/web/guides/get-google-api-clientid"
                target="_blank"
                className="text-accent-primary hover:underline"
                rel="noreferrer"
                aria-label={t("auth.google_secret_aria")}
              >
                {t("common.learn_more")}
              </a>
            ),
          }}
        />
      ),
      placeholder: "GOCShX-ADp4cI0kPqav1gGCBg5bE02E",
      error: Boolean(errors.GOOGLE_CLIENT_SECRET),
      required: true,
    },
  ];

  const GOOGLE_COMMON_SERVICE_DETAILS: TCopyField[] = [
    {
      key: "Origin_URL",
      label: t("auth.origin_url"),
      url: originURL,
      description: (
        <p>
          <RichMessage
            template={t("auth.paste_google")}
            parts={{
              field: <CodeBlock darkerShade>Authorized JavaScript origins</CodeBlock>,
              link: (
                <a
                  href="https://console.cloud.google.com/apis/credentials/oauthclient"
                  target="_blank"
                  className="text-accent-primary hover:underline"
                  rel="noreferrer"
                  aria-label={t("auth.google_console_aria")}
                >
                  {t("common.here")}
                </a>
              ),
            }}
          />
        </p>
      ),
    },
  ];

  const GOOGLE_SERVICE_DETAILS: TCopyField[] = [
    {
      key: "Callback_URI",
      label: t("auth.callback_uri"),
      url: `${originURL}/auth/google/callback/`,
      description: (
        <p>
          <RichMessage
            template={t("auth.paste_google")}
            parts={{
              field: <CodeBlock darkerShade>Authorized Redirect URI</CodeBlock>,
              link: (
                <a
                  href="https://console.cloud.google.com/apis/credentials/oauthclient"
                  target="_blank"
                  className="text-accent-primary hover:underline"
                  rel="noreferrer"
                  aria-label={t("auth.google_console_aria")}
                >
                  {t("common.here")}
                </a>
              ),
            }}
          />
        </p>
      ),
    },
  ];

  return (
    <OAuthProviderForm
      providerName="Google"
      control={control}
      formFields={GOOGLE_FORM_FIELDS}
      switchField={GOOGLE_FORM_SWITCH_FIELD}
      onSave={onSave}
      serviceDetails={GOOGLE_COMMON_SERVICE_DETAILS}
      webServiceDetails={GOOGLE_SERVICE_DETAILS}
    />
  );
}
