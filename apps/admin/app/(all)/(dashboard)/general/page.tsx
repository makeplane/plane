/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// components
import { PageWrapper } from "@/components/common/page-wrapper";
// hooks
import { useInstance } from "@/hooks/store";
// local imports
import { GeneralConfigurationForm } from "./form";
// types
import type { Route } from "./+types/page";
import { useAdminLanguage } from "@/hooks/use-admin-language";

function GeneralPage() {
  const { instance, instanceAdmins, formattedConfig, fetchInstanceConfigurations } = useInstance();
  const { t } = useAdminLanguage();

  useSWR("INSTANCE_CONFIGURATIONS", () => fetchInstanceConfigurations());

  return (
    <PageWrapper
      header={{
        title: t("general.title"),
        description: t("general.description"),
      }}
    >
      {instance && instanceAdmins && formattedConfig && (
        <GeneralConfigurationForm
          instance={instance}
          instanceAdmins={instanceAdmins}
          defaultLanguage={formattedConfig.DEFAULT_LANGUAGE}
        />
      )}
    </PageWrapper>
  );
}

export const meta: Route.MetaFunction = () => [{ title: "General Settings - God Mode" }];

export default observer(GeneralPage);
