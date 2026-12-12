/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { CompanyDashboardRoot } from "@/components/company-dashboard/root";
import { PageHead } from "@/components/core/page-title";

export default function CompanyDashboardPage() {
  const { t } = useTranslation();

  return (
    <>
      <PageHead title={t("company_dashboard.title")} />
      <CompanyDashboardRoot />
    </>
  );
}
