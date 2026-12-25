/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";

const MEMBER_TOPICS = ["tokens", "windows", "used_up", "choose_model"] as const;
const MANAGER_TOPICS = ["layers", "set_caps", "more", "packs", "model_access"] as const;

export function AIUsageGuide({ canManage }: { canManage: boolean }) {
  const { t } = useTranslation();
  const topics = canManage ? [...MEMBER_TOPICS, ...MANAGER_TOPICS] : MEMBER_TOPICS;

  return (
    <section className="flex flex-col gap-2">
      <h4 className="text-h6-medium text-primary">{t("workspace_settings.settings.ai_usage.guide_title")}</h4>
      {topics.map((topic) => (
        <details key={topic} className="rounded-lg border border-subtle px-3 py-2">
          <summary className="cursor-pointer text-body-sm-medium text-primary">
            {t(`workspace_settings.settings.ai_usage.guide_${topic}_q`)}
          </summary>
          <p className="pt-2 text-body-sm-regular whitespace-pre-line text-secondary">
            {t(`workspace_settings.settings.ai_usage.guide_${topic}_a`)}
          </p>
        </details>
      ))}
    </section>
  );
}
