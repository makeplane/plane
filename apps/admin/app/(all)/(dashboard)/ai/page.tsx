/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { PageWrapper } from "@/components/common/page-wrapper";
// hooks
import { useAdminLanguage } from "@/hooks/use-admin-language";
// types
import type { Route } from "./+types/page";
// local
import { AIProviders } from "./providers";

function InstanceAIPage(_props: Route.ComponentProps) {
  const { t } = useAdminLanguage();

  return (
    <PageWrapper
      header={{
        title: t("ai.title"),
        description: t("ai.description"),
      }}
    >
      <AIProviders />
    </PageWrapper>
  );
}

export const meta: Route.MetaFunction = () => [{ title: "Artificial Intelligence Settings - God Mode" }];

export default InstanceAIPage;
