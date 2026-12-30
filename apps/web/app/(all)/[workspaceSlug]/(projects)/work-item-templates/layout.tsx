/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { Outlet, useParams } from "react-router";
import { TemplatesOutline } from "@makeplane/propel/icons";
// plane imports
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { Header } from "@plane/blocks/layout";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
// hooks
import { useUserPermissions } from "@/hooks/store/user";

/** Templates are for everyone but guests. */
function WorkItemTemplatesLayout() {
  const { t } = useTranslation();
  const { workspaceSlug, templateId } = useParams();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const canRead = allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.WORKSPACE);

  if (workspaceUserInfo && !canRead) return <NotAuthorizedView className="h-auto" />;

  return (
    <>
      <AppHeader
        header={
          <Header>
            <Header.LeftItem>
              <Breadcrumbs>
                <Breadcrumbs.Item
                  component={
                    <BreadcrumbLink
                      href={templateId ? `/${workspaceSlug}/work-item-templates` : undefined}
                      label={t("work_item_template.title")}
                      icon={<TemplatesOutline className="size-4 text-tertiary" />}
                      isLast={!templateId}
                    />
                  }
                />
              </Breadcrumbs>
            </Header.LeftItem>
          </Header>
        }
      />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}

export default observer(WorkItemTemplatesLayout);
