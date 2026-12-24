/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
// components
import { ChatRoot } from "@/components/chat/root";
import { PageHead } from "@/components/core/page-title";
import type { Route } from "./+types/page";

function ChatPage({ params }: Route.ComponentProps) {
  const { t } = useTranslation();
  return (
    <>
      <PageHead title={t("chat.menu")} />
      <ChatRoot workspaceSlug={params.workspaceSlug} />
    </>
  );
}

export default observer(ChatPage);
