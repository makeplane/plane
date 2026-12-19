/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
// components
import { PageHead } from "@/components/core/page-title";
import { ProfileOverviewView } from "@/components/profile/overview/view";

export default function ProfileOverviewPage() {
  const { t } = useTranslation();

  return (
    <>
      <PageHead title={t("profile.page_label")} />
      <ProfileOverviewView />
    </>
  );
}
