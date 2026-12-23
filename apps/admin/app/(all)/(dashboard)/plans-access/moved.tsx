/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Navigate, useLocation } from "react-router";
import { movedPath } from "@/lib/admin-nav";

/** Keeps old bookmarks working: the plan pages used to live under billing. */
export default function MovedPage() {
  const { pathname, search } = useLocation();
  return <Navigate to={{ pathname: movedPath(pathname), search }} replace />;
}
