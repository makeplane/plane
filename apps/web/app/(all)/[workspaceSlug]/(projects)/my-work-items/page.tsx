/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
// components
import { PageHead } from "@/components/core/page-title";
import { HomeMyIssues } from "@/components/home/home-my-issues";

/** The work items assigned to the current user: what the "My work items" tab of the Home page held. */
export default function MyWorkItemsPage() {
  const { t } = useTranslation();

  return (
    <>
      <PageHead title={t("home.tabs.my_issues")} />
      <div className="relative h-full w-full overflow-hidden">
        <HomeMyIssues />
      </div>
    </>
  );
}
