/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEmpty } from "lodash-es";
// plane internal packages
import { API_BASE_URL } from "@plane/constants";
import type { IFormattedInstanceConfiguration, TInstanceGitlabAuthenticationConfigurationKeys } from "@plane/types";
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

type GitlabConfigFormValues = Record<TInstanceGitlabAuthenticationConfigurationKeys, string>;

const GITLAB_FORM_SWITCH_FIELD: TControllerSwitchFormField<GitlabConfigFormValues> = {
  name: "ENABLE_GITLAB_SYNC",
  label: "GitLab",
};

export function InstanceGitlabConfigForm(props: Props) {
  const { config } = props;
  const { t } = useAdminLanguage();
  // form data
  const {
    control,
    formState: { errors },
    onSave,
  } = useOAuthProviderConfigForm<GitlabConfigFormValues>("GitLab", {
    GITLAB_HOST: config["GITLAB_HOST"],
    GITLAB_CLIENT_ID: config["GITLAB_CLIENT_ID"],
    GITLAB_CLIENT_SECRET: config["GITLAB_CLIENT_SECRET"],
    ENABLE_GITLAB_SYNC: config["ENABLE_GITLAB_SYNC"] || "0",
  });

  const originURL = !isEmpty(API_BASE_URL) ? API_BASE_URL : typeof window !== "undefined" ? window.location.origin : "";

  const GITLAB_FORM_FIELDS: TControllerInputFormField<GitlabConfigFormValues>[] = [
    {
      key: "GITLAB_HOST",
      type: "text",
      label: t("auth.host"),
      description: (
        <RichMessage template={t("auth.gitlab_host_hint")} parts={{ domain: <CodeBlock>domain.tld</CodeBlock> }} />
      ),
      placeholder: "https://gitlab.com",
      error: Boolean(errors.GITLAB_HOST),
      required: true,
    },
    {
      key: "GITLAB_CLIENT_ID",
      type: "text",
      label: t("auth.application_id"),
      description: (
        <RichMessage
          template={t("auth.get_from")}
          parts={{
            link: (
              <a
                href="https://docs.gitlab.com/ee/integration/oauth_provider.html"
                target="_blank"
                className="text-accent-primary hover:underline"
                rel="noreferrer"
              >
                {t("auth.oauth_settings", { provider: "GitLab" })}
              </a>
            ),
          }}
        />
      ),
      placeholder: "c2ef2e7fc4e9d15aa7630f5637d59e8e4a27ff01dceebdb26b0d267b9adcf3c3",
      error: Boolean(errors.GITLAB_CLIENT_ID),
      required: true,
    },
    {
      key: "GITLAB_CLIENT_SECRET",
      type: "password",
      label: t("auth.secret"),
      description: (
        <RichMessage
          template={t("auth.secret_from")}
          parts={{
            link: (
              <a
                href="https://docs.gitlab.com/ee/integration/oauth_provider.html"
                target="_blank"
                className="text-accent-primary hover:underline"
                rel="noreferrer"
              >
                {t("auth.oauth_settings", { provider: "GitLab" })}
              </a>
            ),
          }}
        />
      ),
      placeholder: "gloas-f79cfa9a03c97f6ffab303177a5a6778a53c61e3914ba093412f68a9298a1b28",
      error: Boolean(errors.GITLAB_CLIENT_SECRET),
      required: true,
    },
  ];

  const GITLAB_SERVICE_FIELD: TCopyField[] = [
    {
      key: "Callback_URL",
      label: t("auth.callback_url"),
      url: `${originURL}/auth/gitlab/callback/`,
      description: (
        <RichMessage
          template={t("auth.paste")}
          parts={{
            field: <CodeBlock darkerShade>Redirect URI</CodeBlock>,
            link: (
              <a
                href="https://docs.gitlab.com/ee/integration/oauth_provider.html"
                target="_blank"
                className="text-accent-primary hover:underline"
                rel="noreferrer"
              >
                {t("auth.oauth_application", { provider: "GitLab" })}
              </a>
            ),
          }}
        />
      ),
    },
  ];

  return (
    <OAuthProviderForm
      providerName="GitLab"
      control={control}
      formFields={GITLAB_FORM_FIELDS}
      switchField={GITLAB_FORM_SWITCH_FIELD}
      onSave={onSave}
      serviceDetails={GITLAB_SERVICE_FIELD}
    />
  );
}
