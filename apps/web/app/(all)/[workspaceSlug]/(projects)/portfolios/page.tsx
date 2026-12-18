/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { PageHead } from "@/components/core/page-title";
import { PortfolioList } from "@/components/portfolios/portfolio-list";
import { useWorkspace } from "@/hooks/store/use-workspace";

function PortfoliosPage() {
  const { currentWorkspace } = useWorkspace();
  return (
    <>
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - Danh mục dự án` : undefined} />
      <PortfolioList />
    </>
  );
}

export default observer(PortfoliosPage);
