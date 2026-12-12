/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { Outlet } from "react-router";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
// local imports
import { TeamsHeader } from "./header";

export default function TeamsLayout() {
  return (
    <>
      <AppHeader header={<TeamsHeader />} />
      {/* isolate: sticky table headers must not paint over the sidebar where it lies on top of the page */}
      <ContentWrapper className="isolate">
        <Outlet />
      </ContentWrapper>
    </>
  );
}
