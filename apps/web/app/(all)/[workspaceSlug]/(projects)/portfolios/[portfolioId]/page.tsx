/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { PageHead } from "@/components/core/page-title";
import { PortfolioDetail } from "@/components/portfolios/portfolio-detail";
import { usePortfolio } from "@/components/portfolios/use-portfolios";

function PortfolioDetailPage() {
  const { workspaceSlug, portfolioId } = useParams();
  const { data } = usePortfolio(workspaceSlug?.toString(), portfolioId?.toString());
  return (
    <>
      <PageHead title={data?.name ? `${data.name} - Danh mục dự án` : undefined} />
      <PortfolioDetail />
    </>
  );
}

export default observer(PortfolioDetailPage);
