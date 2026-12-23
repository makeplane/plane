/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import { Button } from "@makeplane/propel/components/button";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";

type TAccessLockedViewProps = {
  workspaceSlug: string;
  isAdmin: boolean;
  trialEndsAt: string | null;
};

/** Shown in place of a workspace's pages once its trial has ended without a paid plan. */
export function AccessLockedView(props: TAccessLockedViewProps) {
  const { workspaceSlug, isAdmin, trialEndsAt } = props;
  const { t, currentLocale } = useTranslation();
  const router = useAppRouter();

  const trialEndDate = trialEndsAt
    ? new Intl.DateTimeFormat(currentLocale, { dateStyle: "medium" }).format(new Date(trialEndsAt))
    : null;

  return (
    <div className="flex h-full w-full flex-col items-center justify-center gap-4 p-8 text-center">
      <h2 className="text-18 font-semibold text-primary">{t("workspace_access.locked.title")}</h2>
      <p className="max-w-lg text-13 text-secondary">{t("workspace_access.locked.description")}</p>
      {trialEndDate && (
        <p className="text-12 text-tertiary">{t("workspace_access.locked.trial_ended_on", { date: trialEndDate })}</p>
      )}
      {isAdmin ? (
        <Button
          variant="primary"
          size="lg"
          stretch="auto"
          label={t("workspace_access.locked.go_to_billing")}
          onClick={() => router.push(`/${workspaceSlug}/settings/billing`)}
        />
      ) : (
        <p className="text-13 text-secondary">{t("workspace_access.locked.member_message")}</p>
      )}
    </div>
  );
}
