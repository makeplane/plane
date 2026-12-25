/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { useTranslation } from "@plane/i18n";
// components
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { AITokenPacks } from "@/components/settings/workspace/ai-usage/packs";
import { AIModelAccess } from "@/components/settings/workspace/ai-usage/model-access";
import { AIMemberCaps } from "@/components/settings/workspace/ai-usage/member-caps";
import { AIUsageBars } from "@/components/settings/workspace/ai-usage/usage-bars";
import { AIUsageGuide } from "@/components/settings/workspace/ai-usage/guide";
import { AIWorkspaceInstructions } from "@/components/settings/workspace/ai-usage/instructions";
import { AISkills } from "@/components/settings/workspace/ai-usage/skills";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
// services
import { aiQuotaService } from "@/components/settings/workspace/ai-usage/shared";
// local imports
import { AIUsageWorkspaceSettingsHeader } from "./header";

function AIUsagePage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const { currentWorkspace } = useWorkspace();
  const { t } = useTranslation();
  const { data, error, mutate } = useSWR(slug ? `AI_USAGE_${slug}` : null, () => aiQuotaService.usage(slug), {
    refreshInterval: 30_000,
  });

  const title = t("workspace_settings.settings.ai_usage.title");

  return (
    <SettingsContentWrapper header={<AIUsageWorkspaceSettingsHeader />} hugging>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - ${title}` : undefined} />
      <div className="flex w-full flex-col gap-y-8">
        <SettingsHeading title={title} description={t("workspace_settings.settings.ai_usage.description")} />
        {error ? (
          <p className="text-body-sm-regular text-secondary">
            {typeof error?.error === "string" ? error.error : t("workspace_settings.settings.ai_usage.load_failed")}
          </p>
        ) : !data ? (
          <p className="text-body-sm-regular text-tertiary">{t("loading")}</p>
        ) : (
          <>
            <AIUsageBars
              title={t("workspace_settings.settings.ai_usage.mine")}
              usage={data.me}
              blocked={data.blocked}
            />
            {data.workspace && (
              <AIUsageBars title={t("workspace_settings.settings.ai_usage.workspace")} usage={data.workspace} />
            )}
            {data.packs && (
              <AITokenPacks workspaceSlug={slug} purchases={data.packs} shop={data.shop} onChanged={() => mutate()} />
            )}
            {data.can_manage && data.members && data.default_cap && (
              <AIMemberCaps
                workspaceSlug={slug}
                defaultCap={data.default_cap}
                members={data.members}
                onChanged={() => mutate()}
              />
            )}
            {data.can_manage && <AIModelAccess workspaceSlug={slug} />}
            {data.can_manage && <AIWorkspaceInstructions workspaceSlug={slug} />}
            <AISkills workspaceSlug={slug} />
            <AIUsageGuide canManage={data.can_manage} />
          </>
        )}
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(AIUsagePage);
