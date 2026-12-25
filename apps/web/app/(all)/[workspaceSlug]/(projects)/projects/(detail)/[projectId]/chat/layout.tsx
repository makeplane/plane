/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Outlet } from "react-router";
// components
import { ChatHeader } from "@/components/chat/header";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";

export default function ProjectChatLayout() {
  return (
    <>
      <AppHeader header={<ChatHeader labelKey="chat.project_chat" />} />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
