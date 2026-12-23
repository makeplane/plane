/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cn } from "@plane/utils";
import { useAdminLanguage } from "@/hooks/use-admin-language";

type Props = {
  isConfigured: boolean;
};

/**
 * Renders whether the provider credentials of a notification channel are set on this instance.
 * Secret values are never rendered, only the configuration state.
 */
export function ChannelConfiguredStatus(props: Props) {
  const { isConfigured } = props;
  const { t } = useAdminLanguage();

  return (
    <span
      className={cn(
        "rounded-full border border-subtle px-2 py-0.5 text-11 font-medium whitespace-nowrap",
        isConfigured ? "text-success-primary" : "text-tertiary"
      )}
      title={t("notify.status_hint")}
    >
      {t(isConfigured ? "notify.configured" : "notify.not_configured")}
    </span>
  );
}
