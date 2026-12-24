/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useLocation, useParams } from "react-router";

/** The workspace's chat screens, opened from the main menu. A project's chat tab is not one. */
export function useIsChatArea() {
  const { workspaceSlug } = useParams();
  return useLocation().pathname.startsWith(`/${workspaceSlug}/chat`);
}
