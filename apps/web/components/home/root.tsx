/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { ContentWrapper } from "@plane/blocks/layout";
// hooks
import { useHome } from "@/hooks/store/use-home";
import { useUser } from "@/hooks/store/user";
// local imports
import { DashboardWidgets } from "./home-dashboard-widgets";
import { MyTickets } from "./my-tickets/root";
import { TiendaNegocioWidgets } from "./tienda-negocio/root";
import { HomePeekOverviewsRoot } from "../issues/peek-overview/peek-overviews";

export const WorkspaceHomeView = observer(function WorkspaceHomeView() {
  // store hooks
  const { workspaceSlug } = useParams();
  const { data: currentUser } = useUser();
  const { fetchWidgets } = useHome();

  useSWR(
    workspaceSlug ? `HOME_DASHBOARD_WIDGETS_${workspaceSlug}` : null,
    workspaceSlug ? () => fetchWidgets(workspaceSlug?.toString()) : null,
    {
      revalidateIfStale: true,
      revalidateOnFocus: false,
      revalidateOnReconnect: true,
    }
  );

  // TODO: refactor loader implementation
  return (
    <>
      <HomePeekOverviewsRoot />
      <ContentWrapper className="mx-auto scrollbar-hide gap-6 bg-surface-1 px-page-x">
        <div className="mx-auto flex w-full max-w-[960px] flex-col gap-10">
          {workspaceSlug && currentUser && (
            <MyTickets workspaceSlug={workspaceSlug.toString()} userId={currentUser.id} />
          )}
          {workspaceSlug && currentUser && (
            <TiendaNegocioWidgets workspaceSlug={workspaceSlug.toString()} userId={currentUser.id} />
          )}
          <DashboardWidgets />
        </div>
      </ContentWrapper>
    </>
  );
});
