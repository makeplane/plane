/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Outlet } from "react-router";
import { useTranslation } from "@plane/i18n";
import { PageHead } from "@/components/core/page-title";

export default function WorkspaceInvitationsLayout() {
  const { t } = useTranslation();

  return (
    <>
      <PageHead title={t("auth_flow.invitation.workspace_page_title")} />
      <Outlet />
    </>
  );
}
