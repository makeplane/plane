/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { Briefcase } from "lucide-react";
import { Breadcrumbs, Header } from "@plane/ui";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { usePortfolio } from "@/components/portfolios/use-portfolios";

export const PortfoliosHeader = observer(function PortfoliosHeader() {
  const { workspaceSlug, portfolioId } = useParams();
  const slug = workspaceSlug?.toString();
  const { data: portfolio } = usePortfolio(slug, portfolioId?.toString());

  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs>
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label="Danh mục dự án"
                href={`/${slug}/portfolios`}
                icon={<Briefcase className="h-4 w-4 text-tertiary" />}
              />
            }
            isLast={!portfolioId}
          />
          {portfolioId && (
            <Breadcrumbs.Item component={<BreadcrumbLink label={portfolio?.name ?? "..."} />} isLast />
          )}
        </Breadcrumbs>
      </Header.LeftItem>
    </Header>
  );
});
